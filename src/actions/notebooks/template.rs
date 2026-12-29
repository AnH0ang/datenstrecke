const TEMPLATE: &str = r#"import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import datenstrecke as ds

    return ds, mo


@app.cell
def _({argument}):
    {body}
    return


if __name__ == "__main__":
    app.run()
"#;

/// The text of a new notebook: empty, or with a dataset already loaded.
pub fn template(name: &str, dataset: Option<&str>) -> String {
    let (argument, body) = match dataset {
        Some(dataset) => ("ds", format!("ds.dataset(\"{dataset}\").collect()")),
        None => ("mo", format!("mo.md(\"# {name}\")")),
    };

    TEMPLATE.replace("{argument}", argument).replace("{body}", &body)
}
