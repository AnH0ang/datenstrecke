//! The one canonical style of YAML files, so that hand edits and edits on the canvas give the same diffs.

use std::collections::{HashMap, VecDeque};

use pretty_yaml::config::{FormatOptions, LanguageOptions, LayoutOptions, Quotes};

use crate::Refusal;
use crate::document::Document;

/// The fields that every node has, in the order in which people look for them.
const FIRST: [&str; 5] = ["type", "description", "group", "inputs", "outputs"];
const SECTIONS: [&str; 3] = ["datasets:", "transforms:", "notes:"];

/// Fixed indentation, common fields first, one blank line between the entries of a section.
pub fn format(text: &str) -> Result<String, Refusal> {
    let refused = |message: String, line: usize| Refusal::new(format!("Line {line}: {message}")).with_code("syntax");
    Document::parse(text).map_err(|error| refused(error.message, error.line))?;
    let options = FormatOptions {
        layout: LayoutOptions {
            // A mapping in braces stays on its line, as somebody has written it.
            print_width: usize::from(u16::MAX),
            indent_width: 2,
            ..LayoutOptions::default()
        },
        language: LanguageOptions {
            quotes: Quotes::PreferDouble,
            brace_spacing: false,
            indent_block_sequence_in_map: true,
            ..LanguageOptions::default()
        },
    };
    let formatted = pretty_yaml::format_text(text, &options).map_err(|error| refused(error.to_string(), 1))?;
    let formatted = blank_lines(&fields_order(&comments_place(text, &formatted)));

    // Whatever this file does with lines, the content must stay what it was.
    let before = Document::parse(text).map(|document| document.value());
    let after = Document::parse(&formatted).map(|document| document.value());

    match (before, after) {
        (Ok(before), Ok(after)) if before == after => Ok(formatted),
        _ => Err(Refusal::new(
            "The file cannot be formatted without a change to what it says",
        )),
    }
}

fn indent_of(line: &str) -> usize {
    line.len() - line.trim_start().len()
}

/// A comment behind a value keeps its distance, because several of them are often lined up.
fn comments_place(before: &str, after: &str) -> String {
    let mut distances: HashMap<(&str, &str), VecDeque<usize>> = HashMap::new();

    for (value, comment, distance) in before.lines().filter_map(commented) {
        distances
            .entry((key_of(value), comment))
            .or_default()
            .push_back(distance);
    }

    let lines = after.lines().map(|line| {
        let found = commented(line).and_then(|(value, comment, _)| {
            let distance = distances.get_mut(&(key_of(value), comment))?.pop_front()?;

            Some(format!("{value}{}{comment}", " ".repeat(distance)))
        });

        found.unwrap_or_else(|| line.to_owned())
    });

    lines.collect::<Vec<_>>().join("\n") + "\n"
}

/// The value of a line, the comment behind it, and how many blanks are between the two.
fn commented(line: &str) -> Option<(&str, &str, usize)> {
    let start = line.rmatch_indices(" #").map(|(place, _)| place + 1).find(|place| {
        // In quotes it is a part of the text.
        let quotes = |quote| line[..*place].matches(quote).count();

        quotes('"').is_multiple_of(2) && quotes('\'').is_multiple_of(2)
    })?;
    let value = line[..start].trim_end();

    (!value.is_empty()).then(|| (value, &line[start..], start - value.len()))
}

/// What stays the same in a line, however its value is written.
fn key_of(value: &str) -> &str {
    let value = value.trim_start().trim_start_matches("- ");

    value.split([':', ' ']).next().unwrap_or(value)
}

/// Moves the common fields of each node to the top. Each one takes the comments above it along.
fn fields_order(text: &str) -> String {
    let lines: Vec<&str> = text.lines().collect();
    let mut written: Vec<&str> = Vec::with_capacity(lines.len());
    let mut in_section = false;
    let mut at = 0;

    while at < lines.len() {
        let line = lines[at];

        if !line.trim().is_empty() && !line.starts_with([' ', '#']) {
            in_section = SECTIONS[..2].iter().any(|section| line.starts_with(section));
        }

        written.push(line);
        at += 1;

        // A node is a key with two blanks in front. What belongs to it has more.
        if in_section && indent_of(line) == 2 && !line.trim_start().starts_with('#') && line.trim_end().ends_with(':') {
            let end = (at..lines.len())
                .find(|index| !lines[*index].trim().is_empty() && indent_of(lines[*index]) <= 2)
                .unwrap_or(lines.len());
            // Comments and blank lines before the next node belong to that one.
            let end = (at..end)
                .rev()
                .find(|index| indent_of(lines[*index]) > 2 && !lines[*index].trim().is_empty());
            let end = end.map_or(at, |last| last + 1);
            written.extend(ordered(&lines[at..end]));
            at = end;
        }
    }

    written.join("\n") + "\n"
}

fn ordered<'a>(lines: &[&'a str]) -> Vec<&'a str> {
    let mut fields: Vec<(&str, Vec<&'a str>)> = Vec::new();
    let mut above = Vec::new();

    for line in lines {
        let is_field = indent_of(line) == 4 && !line.trim_start().starts_with(['#', '-']);

        if is_field {
            let name = line.trim_start().split(':').next().unwrap_or_default();
            above.push(*line);
            fields.push((name, std::mem::take(&mut above)));
        } else if indent_of(line) == 4 && line.trim_start().starts_with('#') {
            above.push(*line);
        } else if let Some((_, field)) = fields.last_mut().filter(|_| above.is_empty()) {
            field.push(*line);
        } else {
            above.push(*line);
        }
    }

    let place = |name: &str| FIRST.iter().position(|first| *first == name).unwrap_or(FIRST.len());
    fields.sort_by_key(|(name, _)| place(name));

    fields.into_iter().flat_map(|(_, lines)| lines).chain(above).collect()
}

/// One blank line before a section and between its entries, none twice and none at the end.
fn blank_lines(text: &str) -> String {
    let mut written: Vec<&str> = Vec::new();
    let (mut in_section, mut in_entry) = (false, false);
    // The indentation of the key above a `|` or `>` text, in which every blank line counts.
    let mut block: Option<usize> = None;

    for line in text.lines() {
        if block.is_some_and(|outer| line.trim().is_empty() || indent_of(line) > outer) {
            written.push(line);
            continue;
        }

        let content = line.trim_end();
        block = [": |", ": >", ": |-", ": >-", ": |+", ": >+", "- |", "- >"]
            .iter()
            .any(|end| content.ends_with(end))
            .then(|| indent_of(line));

        if content.is_empty() {
            if written.last().is_some_and(|last| !last.trim().is_empty()) {
                written.push("");
            }

            continue;
        }

        let mut apart = false;

        if !content.trim_start().starts_with('#') {
            if indent_of(line) == 0 {
                in_section = SECTIONS.iter().any(|section| content.starts_with(section));
                (apart, in_entry) = (in_section, false);
            } else if in_section && indent_of(line) == 2 {
                (apart, in_entry) = (in_entry, true);
            }
        }

        if apart {
            // Above the comments that belong to the line.
            let comments = written
                .iter()
                .rev()
                .take_while(|line| line.trim_start().starts_with('#'))
                .count();
            let place = written.len() - comments;

            if place > 0 && !written[place - 1].trim().is_empty() {
                written.insert(place, "");
            }
        }

        written.push(content);
    }

    written.join("\n").trim_matches('\n').to_owned() + "\n"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_file_gets_the_one_style() {
        let text = "transforms:\n    # Cut it\n    cut:\n        ops:\n        - limit: 5 # few\n        outputs: { data: small }\n\
                    \n        # Where from\n        inputs: {data: orders}\n        type: query\n    next:\n        type: sync\n\
                    \n\n        inputs: {data: small}\n        outputs: {data: b}\ndatasets:\n  orders: {}\n";
        let formatted = format(text).unwrap();

        assert_eq!(
            formatted,
            "transforms:\n  # Cut it\n  cut:\n    type: query\n    # Where from\n    inputs: {data: orders}\n    \
             outputs: {data: small}\n\n    ops:\n      - limit: 5 # few\n\n  next:\n    type: sync\n\n    \
             inputs: {data: small}\n    outputs: {data: b}\n\ndatasets:\n  orders: {}\n"
        );
        assert_eq!(format(&formatted).unwrap(), formatted);
    }

    #[test]
    fn a_text_of_several_lines_stays_as_it_is() {
        let text = "transforms:\n  a:\n    type: python\n    code: |\n      # one\n\n\n      def f():\n          return 1\n\
                    \x20   outputs: {data: x}\n";
        let formatted = format(text).unwrap();

        assert!(
            formatted.contains("      # one\n\n\n      def f():\n          return 1\n"),
            "{formatted}"
        );
    }

    #[test]
    fn a_comment_behind_a_value_keeps_its_place() {
        let text = "transforms:\n  a:\n    pool: default   # larger machines\n    query: \"a # b\"\n    \
                    params: {x: 1,  y: 2}    # two\n";

        assert_eq!(format(text).unwrap(), text.replace("1,  y", "1, y"));
    }

    #[test]
    fn a_broken_file_is_refused_with_its_line() {
        assert!(format("a: 1\na: 2\n").unwrap_err().message.starts_with("Line 2"));
    }
}
