//! The templates are complete, and their demo data fits their flows.

use std::collections::BTreeSet;
use std::path::Path;
use std::sync::Arc;

use datenstrecke_engine::flow::MANIFEST;
use datenstrecke_engine::local::LocalProject;
use datenstrecke_engine::project::Project;
use datenstrecke_engine::python::Absent;
use datenstrecke_engine::templates::{TEMPLATES, Template, described, find};
use datenstrecke_engine::{check, checks, flowtest, plan, run};
use indexmap::IndexMap;
use jiff::{Timestamp, ZonedDateTime};

/// What only exists where somebody has worked with an example.
const LEFT_OUT: [&str; 5] = ["data", ".venv", ".datenstrecke", "__pycache__", ".DS_Store"];

fn paths(root: &Path, folder: &Path, found: &mut BTreeSet<String>) {
    for entry in std::fs::read_dir(folder).unwrap() {
        let path = entry.unwrap().path();

        if LEFT_OUT.iter().any(|name| path.ends_with(name)) {
            continue;
        }

        if path.is_dir() {
            paths(root, &path, found);
        } else {
            found.insert(path.strip_prefix(root).unwrap().to_str().unwrap().to_owned());
        }
    }
}

#[test]
fn a_template_has_every_file_of_its_example() {
    for name in ["churn", "bikeshare"] {
        let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../examples").join(name);
        let mut wanted = BTreeSet::new();
        paths(&folder, &folder, &mut wanted);

        let files = find(name).unwrap().files(name, None);
        assert_eq!(files.into_keys().collect::<BTreeSet<_>>(), wanted);
    }
}

#[test]
fn a_new_project_has_its_own_name() {
    for template in TEMPLATES {
        let files = template.files("mine", Some(Path::new("/opt/python")));
        assert!(files[MANIFEST].contains("\nproject: mine\n"), "{}", template.name());
        assert!(files["pyproject.toml"].contains("\nname = \"mine\"\n"));
        assert!(files["pyproject.toml"].contains("path = \"/opt/python\""));
        assert!(files["uv.lock"].contains("name = \"mine\""));
        assert!(files["uv.lock"].contains("editable = \"/opt/python\""));
        assert!(!files["uv.lock"].contains("../.."));

        // Without a folder, the package comes from PyPI, and the lockfile keeps every other version.
        let files = template.files("mine", None);
        let required = concat!(
            "datenstrecke[databases,lakes,ml,notebooks]>=",
            env!("CARGO_PKG_VERSION")
        );
        assert!(
            files["pyproject.toml"].contains(required),
            "{}",
            files["pyproject.toml"]
        );
        assert!(!files["pyproject.toml"].contains("tool.uv.sources"));
        assert!(files["uv.lock"].contains("../.."));
    }
}

#[test]
fn a_manifest_gets_any_description() {
    for template in TEMPLATES {
        let mut files = template.files("mine", None);
        let manifest = described(&files[MANIFEST], "Costs: 5 $1 \"a\" day # really\nor less").unwrap();
        files.insert(MANIFEST.to_owned(), manifest);
        let project = Project::load(Arc::new(files));

        assert_eq!(project.errors().count(), 0);
        assert_eq!(
            project.manifest.unwrap().description,
            "Costs: 5 $1 \"a\" day # really\nor less"
        );
    }
}

/// A project from a template on the disk, as `init` makes it.
fn made(template: &dyn Template, folder: &Path) {
    for (path, text) in template.files("mine", None) {
        let file = folder.join(path);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(file, text).unwrap();
    }

    template.seed(&folder.join("data"), &folder.join("data")).unwrap();
}

fn needs_python(project: &Project, step: &str) -> bool {
    ["python", "train", "train_python", "train_auto", "evaluate", "predict"].contains(&project.type_of(step))
        || project.upstream(step).iter().any(|above| needs_python(project, above))
}

#[test]
fn everything_that_needs_no_python_is_built_and_passes_its_checks() {
    let run_date = ZonedDateTime::now().date().to_string();

    for (template, environment) in TEMPLATES
        .into_iter()
        .flat_map(|template| [(template, "prod"), (template, "dev")])
    {
        let folder = tempfile::tempdir().unwrap();
        made(template, folder.path());
        let place = LocalProject::open(folder.path(), environment).unwrap();
        let workspace = place.workspace(&run_date, &IndexMap::new(), Arc::new(Absent)).unwrap();
        let project = &workspace.project;

        let found = check::project(&workspace, false);
        assert_eq!(found.diagnostics, [], "{}", template.name());

        for test in flowtest::run(&workspace, folder.path()) {
            assert!(
                test.passed || needs_python(project, &test.transform),
                "{}: {}: {}",
                template.name(),
                test.name,
                test.message
            );
        }

        let targets: Vec<_> = project
            .order()
            .iter()
            .filter(|step| !needs_python(project, step) && project.enabled(step))
            .cloned()
            .collect();

        if template.name() == "empty" {
            assert_eq!(targets, [] as [std::string::String; 0]);
            continue;
        }

        let plan = plan::create(&workspace, &targets, false, Timestamp::now()).unwrap();
        let results = run::plan(
            &workspace,
            &plan,
            &[],
            |dataset, fingerprint| place.publish(dataset, fingerprint),
            |_| {},
        )
        .unwrap();
        let built = results
            .iter()
            .filter(|result| result.status == run::Status::Built)
            .count();
        assert!(built >= 3, "{}: {built} of {}", template.name(), results.len());

        for result in results {
            assert_eq!(result.error, "", "{} in {environment}", result.node);

            for check in result.checks {
                assert_eq!(check.status, checks::Status::Passed, "{}: {check:?}", result.node);
            }
        }
    }
}

#[test]
fn the_demo_data_is_the_same_in_every_run() {
    for template in ["churn", "bikeshare"].map(|name| find(name).unwrap()) {
        let folders = [(); 2].map(|()| tempfile::tempdir().unwrap());

        for folder in &folders {
            made(template, folder.path());
        }

        let mut files = BTreeSet::new();
        paths(folders[0].path(), &folders[0].path().join("data"), &mut files);

        for file in files {
            let [one, other] = folders
                .each_ref()
                .map(|folder| std::fs::read(folder.path().join(&file)).unwrap());
            assert!(one == other, "{file} differs");
        }
    }
}
