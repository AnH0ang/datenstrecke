use app::actions::runs::{self, NewRun};
use app::config::Paths;
use app::jobs::BuildStep;
use app::models::{
    Approval, ApprovalStatus, CheckResult, CheckStatus, Pointer, Project, Run, RunStatus, RunStep, Snapshot, StepStatus,
};
use app::services::engine::{Logs, Shelf};
use laravel::queue;
use laravel::testing::prelude::*;

use crate::support::{FLOW, Shop};

fn in_prod() -> NewRun {
    NewRun {
        environment: "prod".to_owned(),
        ..NewRun::default()
    }
}

async fn steps(run: &Run) -> laravel::Result<Vec<(String, StepStatus)>> {
    let steps = run.steps().order_by(RunStep::position).get().await?;

    Ok(steps.into_iter().map(|step| (step.node, step.status)).collect())
}

fn named(steps: &[(&str, StepStatus)]) -> Vec<(String, StepStatus)> {
    steps
        .iter()
        .map(|(node, status)| ((*node).to_owned(), *status))
        .collect()
}

#[laravel::test]
async fn a_run_builds_everything_and_moves_the_pointers(_app: Application) -> laravel::Result<()> {
    let shop = Shop::open().await?;
    let mut run = in_prod().start(&shop.project, &shop.owner).await?;
    run.refresh().await?;

    assert_eq!((run.status, run.error.as_str()), (RunStatus::Succeeded, ""));
    assert_eq!(
        steps(&run).await?,
        named(&[("orders", StepStatus::Inlined), ("sum_orders", StepStatus::Built)])
    );

    let snapshot = shop
        .project
        .current_snapshot("prod", "totals")
        .await?
        .expect("a snapshot");
    assert_eq!(
        (snapshot.rows, &*snapshot.columns),
        (Some(2), &vec!["customer".to_owned(), "spent".to_owned()])
    );
    let checks = run.check_results().get().await?;
    assert_eq!(
        checks.iter().map(|check| check.status).collect::<Vec<_>>(),
        [CheckStatus::Passed]
    );

    // Nothing has changed, so nothing is computed.
    let again = in_prod().start(&shop.project, &shop.owner).await?;
    assert_eq!(
        steps(&again).await?,
        named(&[("orders", StepStatus::Inlined), ("sum_orders", StepStatus::Reused)])
    );
    assert_eq!(
        Snapshot::query()
            .filter(Snapshot::project_id.eq(shop.project.id))
            .count()
            .await?,
        1
    );

    Ok(())
}

#[laravel::test]
async fn what_another_process_has_deleted_is_built_again(_app: Application) -> laravel::Result<()> {
    let mut shop = Shop::open().await?;
    shop.build("prod").await?;
    // This process remembers the snapshot, and the one that cleans up is another one.
    let store = laravel::config().section::<Paths>().store.clone();
    std::fs::remove_dir_all(std::path::Path::new(&store).join(&shop.project.slug))?;
    Project::query()
        .filter(Project::id.eq(shop.project.id))
        .increment(Project::cleanups, 1)
        .await?;
    shop.project.refresh().await?;

    let again = shop.build("prod").await?;
    assert_eq!(
        steps(&again).await?,
        named(&[("orders", StepStatus::Inlined), ("sum_orders", StepStatus::Built)])
    );

    Ok(())
}

#[laravel::test]
async fn a_failed_check_leaves_the_pointer_where_it_is(_app: Application) -> laravel::Result<()> {
    let shop = Shop::with(&FLOW.replace("unique: [customer]", "row_count: {min: 100}")).await?;
    let mut run = in_prod().start(&shop.project, &shop.owner).await?;
    run.refresh().await?;

    assert_eq!(run.status, RunStatus::Failed);
    let step = run
        .steps()
        .filter(RunStep::node.eq("sum_orders"))
        .first_or_fail()
        .await?;
    assert_eq!(step.error, "checks failed: totals 0:row_count; pointer not moved");
    assert!(shop.project.current("prod").await?.is_empty());

    Ok(())
}

#[laravel::test]
async fn what_reads_from_a_failed_step_is_skipped(_app: Application) -> laravel::Result<()> {
    let flow = format!(
        "{}
  rank_customers:
    type: query
    inputs: {{data: totals}}
    outputs: {{data: ranked}}
    ops: [{{sort: [customer]}}]
",
        FLOW.replace("unique: [customer]", "row_count: {min: 100}")
    );
    let shop = Shop::with(&flow).await?;
    let mut run = in_prod().start(&shop.project, &shop.owner).await?;
    run.refresh().await?;

    assert_eq!(run.status, RunStatus::Failed);
    let expected = [
        ("orders", StepStatus::Inlined),
        ("sum_orders", StepStatus::Failed),
        ("rank_customers", StepStatus::Skipped),
    ];
    assert_eq!(steps(&run).await?, named(&expected));

    Ok(())
}

#[laravel::test]
async fn a_person_decides_about_a_snapshot(_app: Application) -> laravel::Result<()> {
    let shop = Shop::with(&FLOW.replace("unique: [customer]", "approval: prod")).await?;
    let run = in_prod().start(&shop.project, &shop.owner).await?;
    let mut run = Run::query().with(Run::project).find_or_fail(run.id).await?;

    assert_eq!(run.status, RunStatus::Running);
    assert_eq!(steps(&run).await?[1].1, StepStatus::Waiting);
    assert!(shop.project.current("prod").await?.is_empty());

    let approval = runs::decide(&run, "totals", true, "Looks right", &shop.owner).await?;
    run.refresh().await?;

    assert_eq!(approval.status, ApprovalStatus::Approved);
    assert_eq!(
        (run.status, steps(&run).await?[1].1),
        (RunStatus::Succeeded, StepStatus::Built)
    );
    let pointer = Pointer::query()
        .filter(Pointer::project_id.eq(shop.project.id))
        .first_or_fail()
        .await?;
    assert_eq!(pointer.moved_by_id, Some(shop.owner.id));
    let check = CheckResult::query()
        .filter(CheckResult::run_id.eq(Some(run.id)))
        .first_or_fail()
        .await?;
    assert_eq!(check.status, CheckStatus::Passed);

    // The decision stays with the snapshot, also for another run.
    let again = in_prod().start(&shop.project, &shop.owner).await?;
    assert_eq!(
        Approval::query().filter(Approval::run_id.eq(again.id)).count().await?,
        0
    );

    Ok(())
}

#[laravel::test]
async fn a_rejected_snapshot_fails_the_run(_app: Application) -> laravel::Result<()> {
    let shop = Shop::with(&FLOW.replace("unique: [customer]", "approval: prod")).await?;
    let run = in_prod().start(&shop.project, &shop.owner).await?;
    let mut run = Run::query().with(Run::project).find_or_fail(run.id).await?;
    runs::decide(&run, "totals", false, "Too few", &shop.owner).await?;
    run.refresh().await?;

    assert_eq!(run.status, RunStatus::Failed);
    let step = run
        .steps()
        .filter(RunStep::node.eq("sum_orders"))
        .first_or_fail()
        .await?;
    assert_eq!(
        step.error,
        format!("totals rejected by {}: Too few", shop.owner.label())
    );

    Ok(())
}

#[laravel::test]
async fn a_cancelled_run_starts_nothing_more(app: Application) -> laravel::Result<()> {
    let queue = queue::fake();
    let shop = Shop::open().await?;
    let mut run = in_prod().start(&shop.project, &shop.owner).await?;
    runs::plan(run.id).await?;
    queue.assert_pushed_where::<BuildStep>(|job| job.node == "sum_orders" && job.queue() == "default");

    runs::cancel(&mut run).await?;

    assert_eq!(run.status, RunStatus::Cancelled);
    assert_eq!(steps(&run).await?[1].1, StepStatus::Skipped);
    // The job that was asked for before comes to nothing.
    app.job(BuildStep {
        run_id: run.id,
        node: "sum_orders".to_owned(),
    })
    .await
    .assert_succeeded();
    assert_eq!(steps(&run).await?[1].1, StepStatus::Skipped);
    assert!(runs::cancel(&mut run).await.is_err());

    Ok(())
}

#[laravel::test]
async fn a_wrong_project_is_refused_at_once(_app: Application) -> laravel::Result<()> {
    let shop = Shop::with(&FLOW.replace("{data: orders}", "{data: nothing}")).await?;
    let error = in_prod()
        .start(&shop.project, &shop.owner)
        .await
        .expect_err("nobody writes this dataset");

    assert!(error.to_string().starts_with("flows/shop.yaml:"), "{error}");
    assert_eq!(
        Run::query().filter(Run::project_id.eq(shop.project.id)).count().await?,
        0
    );

    Ok(())
}

#[laravel::test]
async fn a_step_can_be_written_in_python(_app: Application) -> laravel::Result<()> {
    let flow = format!(
        "{FLOW}
  double_spent:
    type: python
    inputs: {{data: totals}}
    outputs: {{data: doubled}}
    code: |
      import polars as pl

      def run(data: pl.LazyFrame) -> pl.LazyFrame:
          print(\"doubling\")
          return data.with_columns(pl.col(\"spent\") * 2)
"
    );
    let shop = Shop::with(&flow).await?;
    let mut run = in_prod().start(&shop.project, &shop.owner).await?;
    run.refresh().await?;
    let step = run
        .steps()
        .filter(RunStep::node.eq("double_spent"))
        .first_or_fail()
        .await?;

    assert_eq!((step.status, step.error.as_str()), (StepStatus::Built, ""));
    let (shelf, id) = (Shelf::from(&shop.project), run.id.to_string());
    let (log, _) = app::services::blocking(move || Logs::read(&shelf, &id, "double_spent", 0)).await?;
    assert!(log.contains("doubling"), "{log}");

    Ok(())
}
