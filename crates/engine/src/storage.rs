//! Files in a folder or in a bucket, under one interface. Polars reads and writes rows itself, and gets the address and
//! the credentials from here.

use std::path::{Path, PathBuf};
use std::sync::Arc;

use bytes::{Bytes, BytesMut};
use futures_util::stream::BoxStream;
use futures_util::{StreamExt, TryStreamExt};
use object_store::path::Path as Key;
use object_store::{ObjectMeta, ObjectStore, ObjectStoreExt, PutPayload, WriteMultipart};
use polars::prelude::cloud::CloudOptions;
use polars::prelude::{CloudScheme, PlRefPath};
use tokio::io::AsyncReadExt;
use tokio_util::io::ReaderStream;
use url::Url;

use crate::Refusal;
use crate::blocking::wait;

#[derive(Clone, Debug)]
pub struct Storage {
    root: Root,
}

#[derive(Clone, Debug)]
enum Root {
    Disk(PathBuf),
    Bucket(Box<Bucket>),
}

#[derive(Clone, Debug)]
struct Bucket {
    /// Such as `s3://lake/raw`, without a slash at its end.
    url: String,
    prefix: Key,
    store: Arc<dyn ObjectStore>,
    options: Arc<CloudOptions>,
}

/// A file or a folder, with its path below the root.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Item {
    pub path: String,
    pub folder: bool,
    pub size: u64,
    /// Changes when the content changes: an `ETag`, or the time of the last change.
    pub version: String,
}

/// Where Polars finds a file.
#[derive(Clone, Debug)]
pub struct Location {
    pub path: PlRefPath,
    pub options: Option<Arc<CloudOptions>>,
}

fn failed(error: impl std::fmt::Display) -> Refusal {
    Refusal::new(error.to_string()).with_code("storage")
}

impl Storage {
    pub fn disk(folder: impl Into<PathBuf>) -> Self {
        Self {
            root: Root::Disk(folder.into()),
        }
    }

    /// A folder, or an address such as `s3://bucket/prefix`. The options have the names of the object store, such as
    /// `aws_access_key_id`. Without them, the credentials of the machine are used.
    pub fn open(address: &str, options: &[(String, String)]) -> Result<Self, Refusal> {
        let Some((scheme, rest)) = address.split_once("://") else {
            return Ok(Self::disk(address));
        };

        if scheme == "file" {
            return Ok(Self::disk(rest));
        }

        let url = address.trim_end_matches('/').to_owned();
        let parsed = Url::parse(&url).map_err(failed)?;
        // What the machine knows comes first, so that a given option wins.
        let known = std::env::vars()
            .map(|(name, value)| (name.to_lowercase(), value))
            .filter(|(name, _)| {
                ["aws_", "google_", "azure_"]
                    .iter()
                    .any(|start| name.starts_with(start))
            });
        let all: Vec<_> = known.chain(options.iter().cloned()).collect();
        let (store, prefix) = object_store::parse_url_opts(&parsed, all).map_err(failed)?;
        let options = CloudOptions::from_untyped_config(CloudScheme::from_path(&url), options.iter().cloned())?;
        let bucket = Bucket {
            url,
            prefix,
            store: Arc::from(store),
            options: Arc::new(options),
        };

        Ok(Self {
            root: Root::Bucket(Box::new(bucket)),
        })
    }

    /// The same storage, with a folder of it as the root.
    #[must_use]
    pub fn within(&self, folder: &str) -> Self {
        let root = match &self.root {
            Root::Disk(root) => Root::Disk(root.join(folder)),
            Root::Bucket(bucket) => Root::Bucket(Box::new(Bucket {
                url: format!("{}/{folder}", bucket.url),
                prefix: join(&bucket.prefix, folder),
                ..(**bucket).clone()
            })),
        };

        Self { root }
    }

    pub fn location(&self, path: &str) -> Location {
        match &self.root {
            Root::Disk(root) => Location {
                path: PlRefPath::new(root.join(path).to_string_lossy()),
                options: None,
            },
            Root::Bucket(bucket) => Location {
                path: PlRefPath::new(format!("{}/{path}", bucket.url)),
                options: Some(Arc::clone(&bucket.options)),
            },
        }
    }

    pub fn read(&self, path: &str) -> Result<Option<Bytes>, Refusal> {
        match &self.root {
            Root::Disk(root) => match std::fs::read(root.join(path)) {
                Ok(content) => Ok(Some(content.into())),
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(None),
                Err(error) => Err(failed(error)),
            },
            Root::Bucket(bucket) => wait(async {
                match bucket.store.get(&join(&bucket.prefix, path)).await {
                    Ok(found) => found.bytes().await.map(Some).map_err(failed),
                    Err(object_store::Error::NotFound { .. }) => Ok(None),
                    Err(error) => Err(failed(error)),
                }
            }),
        }
    }

    /// The content of a file in pieces, for somebody far away. Its size does not matter then.
    pub async fn stream(&self, path: &str) -> Result<BoxStream<'static, std::io::Result<Bytes>>, Refusal> {
        const PIECE: usize = 256 * 1024;

        match &self.root {
            Root::Disk(root) => {
                let file = tokio::fs::File::open(root.join(path)).await.map_err(failed)?;

                Ok(ReaderStream::with_capacity(file, PIECE).boxed())
            }
            Root::Bucket(bucket) => {
                let found = bucket.store.get(&join(&bucket.prefix, path)).await.map_err(failed)?;

                Ok(found.into_stream().map_err(std::io::Error::other).boxed())
            }
        }
    }

    /// Writes a whole file. Nobody ever sees a part of it.
    pub fn write(&self, path: &str, content: impl Into<Bytes>) -> Result<(), Refusal> {
        let content = content.into();

        match &self.root {
            Root::Disk(root) => {
                let target = root.join(path);
                let folder = target.parent().unwrap_or(root);
                std::fs::create_dir_all(folder).map_err(failed)?;
                let draft = tempfile::NamedTempFile::new_in(folder).map_err(failed)?;
                std::fs::write(draft.path(), &content).map_err(failed)?;
                draft.persist(&target).map_err(failed)?;

                Ok(())
            }
            Root::Bucket(bucket) => {
                wait(
                    bucket
                        .store
                        .put(&join(&bucket.prefix, path), PutPayload::from_bytes(content)),
                )
                .map_err(failed)?;

                Ok(())
            }
        }
    }

    /// Whether it is a folder of this machine, where a file can be written and read again at no cost.
    pub const fn is_local(&self) -> bool {
        matches!(self.root, Root::Disk(_))
    }

    /// Puts a file of this machine into the storage, in parts, so that it never has to fit into the memory.
    pub fn upload(&self, file: &Path, path: &str) -> Result<(), Refusal> {
        const PART: usize = 16 * 1024 * 1024;

        match &self.root {
            Root::Disk(root) => {
                self.prepare(path)?;
                std::fs::copy(file, root.join(path)).map_err(failed)?;

                Ok(())
            }
            Root::Bucket(bucket) => wait(async {
                let mut source = tokio::fs::File::open(file).await.map_err(failed)?;
                let target = bucket
                    .store
                    .put_multipart(&join(&bucket.prefix, path))
                    .await
                    .map_err(failed)?;
                let mut upload = WriteMultipart::new_with_chunk_size(target, PART);

                loop {
                    let mut part = BytesMut::with_capacity(PART);

                    if source.read_buf(&mut part).await.map_err(failed)? == 0 {
                        break;
                    }

                    upload.wait_for_capacity(4).await.map_err(failed)?;
                    upload.put(part.freeze());
                }

                upload.finish().await.map_err(failed)?;

                Ok(())
            }),
        }
    }

    /// Makes the folder of a file that somebody else is going to write.
    pub fn prepare(&self, path: &str) -> Result<(), Refusal> {
        match &self.root {
            Root::Disk(root) => std::fs::create_dir_all(root.join(path).parent().unwrap_or(root)).map_err(failed),
            Root::Bucket(_) => Ok(()),
        }
    }

    pub fn size(&self, path: &str) -> Result<u64, Refusal> {
        Ok(self.find(path)?.first().map_or(0, |item| item.size))
    }

    /// Deletes a file, or a folder with everything in it. What is not there is no error.
    pub fn delete(&self, path: &str) -> Result<(), Refusal> {
        match &self.root {
            Root::Disk(root) => {
                let target = root.join(path);
                let deleted = if target.is_dir() {
                    std::fs::remove_dir_all(&target)
                } else {
                    std::fs::remove_file(&target)
                };

                match deleted {
                    Err(error) if error.kind() != std::io::ErrorKind::NotFound => Err(failed(error)),
                    _ => Ok(()),
                }
            }
            Root::Bucket(bucket) => wait(async {
                let key = join(&bucket.prefix, path);
                let mut found = bucket.store.list(Some(&key)).map_ok(|item| item.location);

                while let Some(item) = found.try_next().await.map_err(failed)? {
                    bucket.store.delete(&item).await.map_err(failed)?;
                }

                match bucket.store.delete(&key).await {
                    Err(error) if !matches!(error, object_store::Error::NotFound { .. }) => Err(failed(error)),
                    _ => Ok(()),
                }
            }),
        }
    }

    /// Every file at a path: the file itself, or all files below a folder. Sorted by path.
    pub fn find(&self, path: &str) -> Result<Vec<Item>, Refusal> {
        let mut found = match &self.root {
            Root::Disk(root) => {
                let mut found = Vec::new();
                walk(root, &root.join(path), &mut found).map_err(failed)?;
                found
            }
            Root::Bucket(bucket) => wait(async {
                let key = join(&bucket.prefix, path);

                match bucket.store.head(&key).await {
                    Ok(file) => Ok(vec![bucket.item(&file)]),
                    Err(object_store::Error::NotFound { .. }) => {
                        let found = bucket.store.list(Some(&key)).map_ok(|file| bucket.item(&file));

                        found.try_collect::<Vec<_>>().await.map_err(failed)
                    }
                    Err(error) => Err(failed(error)),
                }
            })?,
        };
        found.sort_unstable_by(|one, other| one.path.cmp(&other.path));

        Ok(found)
    }

    /// What a folder holds, folders first.
    pub fn list(&self, path: &str) -> Result<Vec<Item>, Refusal> {
        let mut found = match &self.root {
            Root::Disk(root) => match std::fs::read_dir(root.join(path)) {
                Ok(entries) => entries
                    .map(|entry| item(root, &entry?.path()))
                    .collect::<std::io::Result<Vec<_>>>()
                    .map_err(failed)?,
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => Vec::new(),
                Err(error) => return Err(failed(error)),
            },
            Root::Bucket(bucket) => {
                let key = join(&bucket.prefix, path);
                let found = wait(bucket.store.list_with_delimiter(Some(&key))).map_err(failed)?;
                let folders = found.common_prefixes.iter().map(|folder| Item {
                    path: bucket.below(folder),
                    folder: true,
                    size: 0,
                    version: String::new(),
                });

                folders
                    .chain(found.objects.iter().map(|file| bucket.item(file)))
                    .collect()
            }
        };
        found.sort_unstable_by(|one, other| (!one.folder, &one.path).cmp(&(!other.folder, &other.path)));

        Ok(found)
    }
}

impl Bucket {
    /// The path below the root.
    fn below(&self, key: &Key) -> String {
        key.as_ref()
            .strip_prefix(self.prefix.as_ref())
            .unwrap_or(key.as_ref())
            .trim_start_matches('/')
            .to_owned()
    }

    fn item(&self, file: &ObjectMeta) -> Item {
        let version = file.e_tag.clone().unwrap_or_else(|| file.last_modified.to_rfc3339());

        Item {
            path: self.below(&file.location),
            folder: false,
            size: file.size,
            version,
        }
    }
}

fn join(prefix: &Key, path: &str) -> Key {
    path.split('/')
        .filter(|part| !part.is_empty())
        .fold(prefix.clone(), object_store::path::Path::join)
}

fn walk(root: &Path, path: &Path, found: &mut Vec<Item>) -> std::io::Result<()> {
    if path.is_dir() {
        for entry in std::fs::read_dir(path)? {
            walk(root, &entry?.path(), found)?;
        }
    } else if path.exists() {
        found.push(item(root, path)?);
    }

    Ok(())
}

fn item(root: &Path, path: &Path) -> std::io::Result<Item> {
    let about = path.metadata()?;
    let changed = about
        .modified()?
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let below = path
        .strip_prefix(root)
        .unwrap_or(path)
        .components()
        .map(|part| part.as_os_str().to_string_lossy());

    Ok(Item {
        path: below.collect::<Vec<_>>().join("/"),
        folder: about.is_dir(),
        size: if about.is_dir() { 0 } else { about.len() },
        version: changed.as_nanos().to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn files_are_written_found_and_deleted() {
        let folder = tempfile::tempdir().unwrap();
        let storage = Storage::disk(folder.path());

        storage.write("a/b/one.txt", "one").unwrap();
        storage.write("a/two.txt", "two!").unwrap();

        assert_eq!(storage.read("a/b/one.txt").unwrap().unwrap(), "one");
        assert_eq!(storage.read("a/none.txt").unwrap(), None);
        assert_eq!(storage.size("a/two.txt").unwrap(), 4);
        assert_eq!(
            storage
                .find("a")
                .unwrap()
                .iter()
                .map(|item| item.path.as_str())
                .collect::<Vec<_>>(),
            ["a/b/one.txt", "a/two.txt",]
        );
        let listed = storage.within("a").list("").unwrap();
        assert_eq!(
            listed
                .iter()
                .map(|item| (item.path.as_str(), item.folder))
                .collect::<Vec<_>>(),
            [("b", true), ("two.txt", false),]
        );

        storage.delete("a").unwrap();
        storage.delete("a").unwrap();
        assert_eq!(storage.find("").unwrap(), []);
    }
}
