use indexmap::IndexMap;

use crate::flow::Holds;

/// The port of the main table, on both sides.
pub const DATA: &str = "data";
/// The port of the second table of a join.
pub const OTHER: &str = "other";

/// An input of a transform. A kind of `None` takes what the code asks for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Port {
    pub holds: Option<Holds>,
    pub required: bool,
}

impl Port {
    pub const TABLE: Self = Self {
        holds: Some(Holds::Table),
        required: true,
    };
    pub const MODEL: Self = Self {
        holds: Some(Holds::Model),
        required: true,
    };
    /// A table that may be left out.
    pub const SPARE: Self = Self {
        holds: Some(Holds::Table),
        required: false,
    };
    pub const ANY: Self = Self {
        holds: None,
        required: false,
    };
}

/// The ports of a transform, as far as its definition tells.
#[derive(Clone, Debug, Default)]
pub struct Signature {
    pub inputs: IndexMap<String, Port>,
    /// `None` means that only the code knows.
    pub outputs: Option<IndexMap<String, Holds>>,
    /// What an input with another name must be. `None` means that no other input may be named.
    pub more: Option<Port>,
    /// Outputs that need no dataset. Without one, their rows are not written.
    pub spare: Vec<&'static str>,
}

impl Signature {
    pub fn takes(inputs: &[(&str, Port)]) -> Self {
        Self {
            inputs: inputs.iter().map(|(name, port)| ((*name).to_owned(), *port)).collect(),
            outputs: Some(IndexMap::new()),
            ..Self::default()
        }
    }

    #[must_use]
    pub fn gives<T: Into<String>>(mut self, outputs: impl IntoIterator<Item = (T, Holds)>) -> Self {
        self.outputs = Some(outputs.into_iter().map(|(name, holds)| (name.into(), holds)).collect());
        self
    }

    #[must_use]
    pub const fn and_more(mut self, port: Port) -> Self {
        self.more = Some(port);
        self
    }
}
