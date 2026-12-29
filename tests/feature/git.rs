use app::services::git::{MAIN, Merged, Repository};
use app::support::Problem;
use laravel::testing::prelude::*;

use crate::support::{author, changes};

fn repository(name: &str) -> laravel::Result<Repository> {
    let repository = Repository::create(name)?;
    repository.write(
        MAIN,
        &changes(&[("a.txt", "one\ntwo\nthree\n"), ("b.txt", "b\n")]),
        "Start",
        &author(),
        None,
    )?;

    Ok(repository)
}

fn code<T>(result: laravel::Result<T>) -> String {
    let error = result.err().expect("this is refused");

    error
        .downcast_ref::<Problem>()
        .expect("the reason is known")
        .reason()
        .code
        .to_string()
}

#[laravel::test]
fn a_commit_is_written_only_on_the_newest_one(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-write")?;
    let first = repository.commit_id(MAIN)?;
    let second = repository.write(MAIN, &changes(&[("a.txt", "new\n")]), "Second", &author(), Some(&first))?;

    assert!(second.is_some());
    assert_eq!(repository.text(MAIN, "a.txt")?.0, "new\n");
    assert_eq!(repository.text(&first, "a.txt")?.0, "one\ntwo\nthree\n");
    // Somebody else still looks at the first commit.
    let late = repository.write(MAIN, &changes(&[("a.txt", "late\n")]), "Late", &author(), Some(&first));
    assert_eq!(code(late), "stale_branch");
    // The same text again is no commit.
    assert_eq!(
        repository.write(MAIN, &changes(&[("a.txt", "new\n")]), "Same", &author(), None)?,
        None
    );

    let history = repository.history(MAIN, 10)?;
    assert_eq!(
        history.iter().map(|commit| commit.message.as_str()).collect::<Vec<_>>(),
        ["Second", "Start"]
    );
    assert_eq!(history[0].author, "Ada");

    Ok(())
}

#[laravel::test]
fn a_file_can_be_deleted(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-delete")?;
    repository.write(MAIN, &[("b.txt".to_owned(), None)].into(), "Delete", &author(), None)?;

    assert_eq!(
        repository
            .files(MAIN)?
            .iter()
            .map(|file| file.path.as_str())
            .collect::<Vec<_>>(),
        ["a.txt"]
    );
    assert_eq!(code(repository.text(MAIN, "b.txt")), "unknown_file");

    Ok(())
}

#[laravel::test]
fn branches_say_how_far_they_are_from_main(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-branches")?;
    repository.create_branch("dev/ada", MAIN)?;
    repository.write(
        "dev/ada",
        &changes(&[("c.txt", "c\n")]),
        "On the branch",
        &author(),
        None,
    )?;
    repository.write(MAIN, &changes(&[("d.txt", "d\n")]), "On main", &author(), None)?;
    let branches = repository.branches()?;

    assert_eq!(
        branches.iter().map(|branch| branch.name.as_str()).collect::<Vec<_>>(),
        [MAIN, "dev/ada"]
    );
    assert_eq!((branches[1].ahead, branches[1].behind), (1, 1));
    assert_eq!(code(repository.create_branch("dev/ada", MAIN)), "branch_exists");
    assert_eq!(code(repository.create_branch("prod", MAIN)), "branch_name");
    assert_eq!(code(repository.create_branch("a..b", MAIN)), "branch_name");

    repository.delete_branch("dev/ada")?;
    assert_eq!(repository.branches()?.len(), 1);

    Ok(())
}

#[laravel::test]
fn a_merge_asks_only_about_the_same_lines(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-merge")?;
    repository.create_branch("feature", MAIN)?;
    repository.write(
        "feature",
        &changes(&[("a.txt", "one\nTWO\nthree\n")]),
        "Feature",
        &author(),
        None,
    )?;
    repository.write(MAIN, &changes(&[("b.txt", "other\n")]), "Elsewhere", &author(), None)?;

    assert!(repository.merge_preview("feature", MAIN)?.is_empty());

    repository.write(
        MAIN,
        &changes(&[("a.txt", "one\nzwei\nthree\n")]),
        "The same line",
        &author(),
        None,
    )?;
    let before = repository.commit_id(MAIN)?;
    let Merged::Conflicting(conflicts) = repository.merge("feature", MAIN, "Merge", &author(), &[].into())? else {
        panic!("both have changed the second line");
    };

    assert_eq!(
        conflicts["a.txt"],
        "one\n<<<<<<< ours\nzwei\n=======\nTWO\n>>>>>>> theirs\nthree\n"
    );
    assert_eq!(repository.commit_id(MAIN)?, before, "nothing was written");

    let chosen = [("a.txt".to_owned(), "one\nboth\nthree\n".to_owned())].into();
    let merged = repository.merge("feature", MAIN, "Merge", &author(), &chosen)?;
    assert_eq!(merged, Merged::Done(repository.commit_id(MAIN)?));
    assert_eq!(repository.text(MAIN, "a.txt")?.0, "one\nboth\nthree\n");
    assert_eq!(repository.commit(MAIN)?.parents.len(), 2);
    // Everything is there already.
    assert_eq!(
        repository.merge("feature", MAIN, "Again", &author(), &[].into())?,
        Merged::Done(repository.commit_id(MAIN)?)
    );

    Ok(())
}

#[laravel::test]
fn a_commit_can_be_taken_back(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-revert")?;
    let first = repository.commit_id(MAIN)?;
    let files = [
        ("a.txt".to_owned(), Some("changed\n".to_owned())),
        ("new.txt".to_owned(), Some("new\n".to_owned())),
    ];
    let second = repository
        .write(MAIN, &files.into(), "Change", &author(), None)?
        .expect("something changes");
    let undone = repository.undone(&second)?;

    assert_eq!(undone["a.txt"].as_deref(), Some("one\ntwo\nthree\n"));
    assert_eq!(undone["new.txt"], None);

    repository.revert(MAIN, &second, &author())?;
    assert_eq!(repository.files(MAIN)?, repository.files(&first)?);
    assert_eq!(repository.commit(MAIN)?.message, "Revert “Change”");
    assert_eq!(code(repository.revert(MAIN, &first, &author())), "first_commit");

    Ok(())
}

#[laravel::test]
fn a_checkout_holds_the_files_of_its_commit(_app: Application) -> laravel::Result<()> {
    let repository = repository("git-checkout")?;
    let folder = repository.checkout(MAIN)?;

    assert_eq!(std::fs::read_to_string(folder.join("a.txt"))?, "one\ntwo\nthree\n");
    assert_eq!(repository.checkout(MAIN)?, folder);
    assert_eq!(
        std::fs::read_dir(folder.parent().expect("a parent"))?.count(),
        1,
        "no draft is left"
    );

    Repository::delete("git-checkout")?;
    assert!(!folder.exists());

    Ok(())
}
