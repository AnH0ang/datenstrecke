//! YAML 1.2 with the line of everything in it, so that an error can say where it is.

use indexmap::IndexMap;
use saphyr_parser::{Event, Parser, ScalarStyle};
use serde_json::{Map, Number, Value};

#[derive(Clone, Debug, PartialEq, Eq, thiserror::Error)]
#[error("{message}")]
pub struct DocumentError {
    pub message: String,
    pub line: usize,
}

/// One YAML mapping. Anchors, aliases, merge keys and duplicate keys are errors.
#[derive(Clone, Debug)]
pub struct Document {
    root: Node,
}

#[derive(Clone, Debug)]
struct Node {
    line: usize,
    content: Content,
}

#[derive(Clone, Debug)]
enum Content {
    Scalar(Value),
    /// A text that starts below its key, so that a place inside it has a line of its own.
    Block(String),
    Sequence(Vec<Node>),
    Mapping(IndexMap<String, Entry>),
}

#[derive(Clone, Debug)]
struct Entry {
    line: usize,
    value: Node,
}

impl Document {
    pub fn parse(text: &str) -> Result<Self, DocumentError> {
        let mut reader = Reader {
            parser: Parser::new_from_str(text),
            documents: 0,
        };
        let mut root = None;

        while let Some((event, line)) = reader.next()? {
            if !matches!(
                event,
                Event::StreamStart | Event::StreamEnd | Event::DocumentStart(_) | Event::DocumentEnd
            ) {
                root = Some(reader.node(event, line)?);
            }
        }

        match root {
            None
            | Some(Node {
                content: Content::Scalar(Value::Null),
                ..
            }) => Ok(Self {
                root: Node {
                    line: 1,
                    content: Content::Mapping(IndexMap::new()),
                },
            }),
            Some(
                root @ Node {
                    content: Content::Mapping(_),
                    ..
                },
            ) => Ok(Self { root }),
            Some(_) => Err(DocumentError {
                message: "The file must be a mapping".into(),
                line: 1,
            }),
        }
    }

    pub fn value(&self) -> Value {
        self.root.value()
    }

    /// The line of a path, and the path as far as it exists. Parts that name no key are skipped.
    pub fn place(&self, path: &str) -> (usize, String) {
        let (mut node, mut line, mut shown) = (&self.root, 1, Vec::new());

        for part in path.split('.').filter(|part| !part.is_empty()) {
            let found = match &node.content {
                Content::Mapping(entries) => entries.get(part).map(|entry| (entry.line, &entry.value)),
                Content::Sequence(items) => part
                    .parse::<usize>()
                    .ok()
                    .and_then(|index| items.get(index))
                    .map(|item| (item.line, item)),
                Content::Block(_) => {
                    line += part.parse::<usize>().unwrap_or_default();
                    None
                }
                Content::Scalar(_) => None,
            };

            if let Some((at, next)) = found {
                (line, node) = (at, next);
                shown.push(part);
            }
        }

        (line, shown.join("."))
    }
}

impl Node {
    fn value(&self) -> Value {
        match &self.content {
            Content::Scalar(value) => value.clone(),
            Content::Block(text) => Value::String(text.clone()),
            Content::Sequence(items) => items.iter().map(Self::value).collect(),
            Content::Mapping(entries) => Value::Object(
                entries
                    .iter()
                    .map(|(key, entry)| (key.clone(), entry.value.value()))
                    .collect::<Map<_, _>>(),
            ),
        }
    }
}

struct Reader<'text, T: saphyr_parser::Input> {
    parser: Parser<'text, T>,
    documents: usize,
}

impl<'text, T: saphyr_parser::Input> Reader<'text, T> {
    fn next(&mut self) -> Result<Option<(Event<'text>, usize)>, DocumentError> {
        let Some(found) = self.parser.next_event() else {
            return Ok(None);
        };
        let (event, span) = found.map_err(|error| DocumentError {
            message: error.info().to_owned(),
            line: error.marker().line(),
        })?;
        let line = span.start.line();
        let refused = |message: &str| {
            Err(DocumentError {
                message: message.into(),
                line,
            })
        };

        match &event {
            Event::Alias(_) => return refused("Aliases are not allowed. Write the value out"),
            Event::Scalar(_, _, anchor, _) | Event::SequenceStart(anchor, _) | Event::MappingStart(anchor, _)
                if *anchor > 0 =>
            {
                return refused("Anchors are not allowed. Write the value out");
            }
            Event::Scalar(text, ScalarStyle::Plain, ..) if text == "<<" => {
                return refused("Merge keys are not allowed. Write the values out");
            }
            Event::DocumentStart(_) => {
                self.documents += 1;

                if self.documents > 1 {
                    return refused("A file holds one document");
                }
            }
            _ => {}
        }

        Ok(Some((event, line)))
    }

    fn node(&mut self, event: Event<'text>, line: usize) -> Result<Node, DocumentError> {
        let content = match event {
            Event::Scalar(text, ScalarStyle::Plain, ..) => Content::Scalar(plain(&text)),
            Event::Scalar(text, ScalarStyle::Literal, ..) => Content::Block(text.into_owned()),
            Event::Scalar(text, ..) => Content::Scalar(Value::String(text.into_owned())),
            Event::SequenceStart(..) => self.sequence()?,
            Event::MappingStart(..) => self.mapping()?,
            _ => Content::Scalar(Value::Null),
        };

        Ok(Node { line, content })
    }

    fn sequence(&mut self) -> Result<Content, DocumentError> {
        let mut items = Vec::new();

        while let Some((event, line)) = self.next()? {
            if event == Event::SequenceEnd {
                break;
            }

            items.push(self.node(event, line)?);
        }

        Ok(Content::Sequence(items))
    }

    fn mapping(&mut self) -> Result<Content, DocumentError> {
        let mut entries = IndexMap::new();

        while let Some((event, line)) = self.next()? {
            let key = match event {
                Event::MappingEnd => break,
                Event::Scalar(text, ..) => text.into_owned(),
                _ => {
                    return Err(DocumentError {
                        message: "A key must be a text".into(),
                        line,
                    });
                }
            };
            let Some((event, at)) = self.next()? else { break };
            let value = self.node(event, at)?;

            if entries.contains_key(&key) {
                return Err(DocumentError {
                    message: format!("The key {key} is there twice: duplicate key"),
                    line,
                });
            }

            entries.insert(key, Entry { line, value });
        }

        Ok(Content::Mapping(entries))
    }
}

/// A plain scalar by the core schema of YAML 1.2, in which `yes` and `no` are texts.
fn plain(text: &str) -> Value {
    match text {
        "" | "~" | "null" | "Null" | "NULL" => return Value::Null,
        "true" | "True" | "TRUE" => return Value::Bool(true),
        "false" | "False" | "FALSE" => return Value::Bool(false),
        _ => {}
    }

    if let Some(number) = integer(text) {
        return Value::Number(number.into());
    }

    let looks_like_a_number = text
        .starts_with(|first: char| first.is_ascii_digit() || matches!(first, '-' | '+' | '.'))
        && text
            .chars()
            .all(|part| part.is_ascii_digit() || matches!(part, '-' | '+' | '.' | 'e' | 'E'))
        && text.contains(|part: char| part.is_ascii_digit());

    text.parse::<f64>()
        .ok()
        .filter(|_| looks_like_a_number)
        .and_then(Number::from_f64)
        .map_or_else(|| Value::String(text.to_owned()), Value::Number)
}

fn integer(text: &str) -> Option<i64> {
    if let Some(digits) = text.strip_prefix("0x") {
        return i64::from_str_radix(digits, 16).ok();
    }

    if let Some(digits) = text.strip_prefix("0o") {
        return i64::from_str_radix(digits, 8).ok();
    }

    text.parse().ok()
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn value_of(text: &str) -> Value {
        Document::parse(text).unwrap().value()
    }

    #[test]
    fn only_true_and_false_are_booleans() {
        assert_eq!(
            value_of("on: yes\nno: NO\nreal: true\n"),
            json!({ "on": "yes", "no": "NO", "real": true })
        );
    }

    #[test]
    fn scalars_follow_the_core_schema() {
        let text = "quoted: \"1\"\nblock: |\n  a\nhex: 0x1F\nfloat: 1.50\nday: 2026-01-31\nversion: 1.2.3\nempty:\n";

        assert_eq!(
            value_of(text),
            json!({
                "quoted": "1", "block": "a\n", "hex": 31, "float": 1.5,
                "day": "2026-01-31", "version": "1.2.3", "empty": null,
            })
        );
    }

    #[test]
    fn a_bad_document_names_its_line() {
        for (text, message, line) in [
            ("a: &x 1\nb: *x\n", "Anchors", 1),
            ("a: 1\n---\nb: 2\n", "one document", 2),
            ("a: 1\na: 2\n", "duplicate", 2),
            ("- 1\n", "mapping", 1),
            ("a:\n  <<: {x: 1}\n", "Merge keys", 2),
        ] {
            let error = Document::parse(text).unwrap_err();

            assert!(error.message.contains(message), "{text:?} gives {:?}", error.message);
            assert_eq!(error.line, line, "{text:?}");
        }

        assert!(Document::parse("a: *x\n").is_err());
        assert!(Document::parse("a: [1\n").is_err());
    }

    #[test]
    fn a_place_has_a_line_also_inside_of_a_text() {
        let text = "transforms:\n  cut:\n    ops:\n      - limit: 5\n      - filter: a > 1\n    code: |\n      one\n      two\n";
        let document = Document::parse(text).unwrap();

        assert_eq!(
            document.place("transforms.cut.ops.1.filter"),
            (5, "transforms.cut.ops.1.filter".into())
        );
        assert_eq!(document.place("transforms.cut.ops.1.Filter.filter").0, 5);
        assert_eq!(
            document.place("transforms.cut.code.2"),
            (8, "transforms.cut.code".into())
        );
        assert_eq!(document.place("transforms.gone"), (1, "transforms".into()));
    }

    #[test]
    fn an_empty_file_is_an_empty_mapping() {
        assert_eq!(value_of(""), json!({}));
        assert_eq!(value_of("# nothing yet\n"), json!({}));
    }
}
