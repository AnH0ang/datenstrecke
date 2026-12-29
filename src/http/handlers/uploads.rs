use laravel::http::{Created, NoContent, UploadedFile};
use laravel::prelude::*;
use serde::Serialize;

use crate::models::Project;
use crate::services::blocking;
use crate::services::uploads::{self, Upload};

#[derive(Serialize)]
pub struct Uploads {
    files: Vec<Upload>,
}

/// The files of the built-in connection `project`.
pub async fn index(project: Project) -> laravel::Result<Json<Uploads>> {
    let data = project.data_folder();
    let files = blocking(move || uploads::list(&data)).await?;

    Ok(Json(Uploads { files }))
}

#[laravel::input]
#[validate(authenticated)]
pub struct StoreUpload {
    #[validate(required)]
    file: UploadedFile,
}

#[derive(Serialize)]
pub struct Stored {
    name: String,
}

/// Uploads a file to the built-in connection `project`. It replaces a file with the same name.
pub async fn store(project: Project, Valid(input): Valid<StoreUpload>) -> laravel::Result<Created<Stored>> {
    let (data, name) = (project.data_folder(), input.file.client_name().to_owned());
    let name = blocking(move || {
        uploads::keep(&data, &name, input.file.path())?;

        Ok(name)
    });

    Ok(Created(Stored { name: name.await? }))
}

/// Deletes a file of the built-in connection `project`, also when a dataset still reads it.
pub async fn destroy(project: Project, Params((_, name)): Params<(String, String)>) -> laravel::Result<NoContent> {
    let data = project.data_folder();
    blocking(move || uploads::delete(&data, &name)).await?;

    Ok(NoContent)
}
