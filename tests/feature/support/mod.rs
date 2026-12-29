pub mod contract;
pub mod language_model;

use std::collections::BTreeMap;

use app::access::Environments;
use app::actions::runs::NewRun;
use app::models::{Project, Role, RoleBinding, Run, User};
use app::services::git::{Author, MAIN, Repository};
use laravel::model::create;
use laravel::str::Uuid;

/// A shop with orders per customer. Its flow is `flows/shop.yaml`.
pub const MANIFEST: &str = "version: 2\nproject: shop\n";
pub const FLOW: &str = "
datasets:
  orders: {connection: project, path: orders.csv}
  totals:
    checks:
      - unique: [customer]
transforms:
  sum_orders:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - group_by: {by: [customer], agg: {spent: SUM(amount)}}
      - sort: [customer]
";
pub const ORDERS: &str = "customer,amount\nada,10\ngrace,5\nada,7\n";

pub fn author() -> Author {
    Author {
        name: "Ada".to_owned(),
        email: "ada@example.com".to_owned(),
    }
}

pub fn changes(files: &[(&str, &str)]) -> BTreeMap<String, Option<String>> {
    files
        .iter()
        .map(|(path, text)| ((*path).to_owned(), Some((*text).to_owned())))
        .collect()
}

/// A project with a repository, and with files that somebody has uploaded.
pub struct Shop {
    pub project: Project,
    pub owner: User,
}

impl Shop {
    pub async fn open() -> laravel::Result<Self> {
        Self::with(FLOW).await
    }

    pub async fn with(flow: &str) -> laravel::Result<Self> {
        let owner = User::factory().create().await?;
        let project = Project::factory().create().await?;
        let repository = Repository::create(&project.slug)?;
        let files = changes(&[("datenstrecke.yaml", MANIFEST), ("flows/shop.yaml", flow)]);
        repository.write(MAIN, &files, "Start", &author(), None)?;
        let shop = Self { project, owner };
        shop.upload("orders.csv", ORDERS)?;
        shop.admit(&shop.owner).await?;

        Ok(shop)
    }

    pub fn upload(&self, name: &str, text: &str) -> laravel::Result<()> {
        let folder = self.project.data_folder().join("uploads");
        std::fs::create_dir_all(&folder)?;

        Ok(std::fs::write(folder.join(name), text)?)
    }

    pub fn repository(&self) -> laravel::Result<Repository> {
        Repository::open(&self.project.slug)
    }
}

impl Shop {
    /// Gives somebody everything in this project.
    pub async fn admit(&self, user: &User) -> laravel::Result<()> {
        self.grant(user, &["*"], Environments::All).await
    }

    pub async fn grant(&self, user: &User, scopes: &[&str], environments: Environments) -> laravel::Result<()> {
        let scopes: Vec<_> = scopes.iter().map(|scope| (*scope).to_owned()).collect();
        let role = create!(Role {
            name: format!("role-{}", Uuid::now_v7()),
            scopes
        })
        .await?;
        create!(RoleBinding {
            role_id: role.id,
            user_id: Some(user.id),
            project_id: Some(self.project.id),
            environments
        })
        .await?;

        Ok(())
    }

    pub fn url(&self, path: &str) -> String {
        format!("/api/v1/projects/{}{path}", self.project.slug)
    }

    /// Builds everything in an environment.
    pub async fn build(&self, environment: &str) -> laravel::Result<Run> {
        let run = NewRun {
            environment: environment.to_owned(),
            ..NewRun::default()
        };
        let mut run = run.start(&self.project, &self.owner).await?;
        run.refresh().await?;

        Ok(run)
    }
}
