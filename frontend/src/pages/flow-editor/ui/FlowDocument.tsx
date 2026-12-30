/** The flows as a document that needs no Studio to read: one HTML file with the picture, which also prints well. */
import { t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import type { ReactNode } from "react";

import {
  checkKey,
  type FlowGraph,
  flowName,
  type FlowNode,
  linkRead,
  ordered,
  tableOf,
  type Value,
} from "@/entities/flow";
import type { CheckRunOutput, NodeState } from "@/shared/api";
import { language, word } from "@/shared/i18n";
import { Markdown, MarkdownLine } from "@/shared/kit";
import { moment, rows } from "@/shared/lib/format";
import { htmlOf } from "@/shared/lib/markup";
import { capital, textOf } from "@/shared/lib/text";
import { opSummary, opTitle } from "@/widgets/node-form";

type Props = {
  project: string;
  env: string;
  /** One flow, or empty for all of them. */
  flow: string;
  graph: FlowGraph;
  check: CheckRunOutput | undefined;
  states: Record<string, NodeState>;
  /** The canvas as SVG. */
  picture: string;
};

const STYLE = `
:root { color-scheme: light; }
body { max-width: 60rem; margin: 3rem auto; padding: 0 1.5rem; color: #000f1d; background: #fff;
  font: 15px/1.6 "DM Sans", ui-sans-serif, system-ui, sans-serif; }
h1 { font-size: 2rem; line-height: 1.2; margin: 0; } h2 { margin: 3rem 0 .5rem; border-bottom: 2px solid; }
h3 { margin: 2rem 0 .25rem; font: 700 1rem ui-monospace, Menlo, Consolas, monospace; break-after: avoid; }
code, pre, td:first-child { font: 13px/1.5 ui-monospace, Menlo, Consolas, monospace; }
pre { padding: .75rem 1rem; background: #f2eee4; border: 1px solid; overflow: auto; white-space: pre-wrap; }
table { width: 100%; margin: .75rem 0; border-collapse: collapse; } p { margin: .5rem 0; }
th, td { padding: .3rem .75rem .3rem 0; border-bottom: 1px solid #cbc6b9; text-align: left; vertical-align: top; }
figure { margin: 2rem 0; } figure svg { width: 100%; height: auto; border: 2px solid; }
blockquote { margin: .75rem 0; padding: .5rem 1rem; background: #fff2ad; border: 1px solid; white-space: pre-wrap; }
.kind { font: 500 .8rem ui-sans-serif, system-ui, sans-serif; color: #4b5359; }
a { color: inherit; } ul, ol { margin: .5rem 0; padding-left: 1.5rem; }
@media print { body { margin: 0; max-width: none; } figure, tr, pre { break-inside: avoid; } }
`;

/** The settings of a transform that have no place of their own in the document. */
const SHOWN = new Set(["type", "description", "group", "inputs", "outputs", "ops", "query", "code", "enabled"]);

/** A setting as people write it down. */
const shown = (value: unknown): string =>
  Array.isArray(value) && value.every((item) => textOf(item))
    ? value.map(String).join(", ")
    : textOf(value) || JSON.stringify(value);

/** The columns that a step computes, each with its expression. */
const computed = (op: Value): [string, string][] => {
  const { agg } = (op.group_by ?? {}) as { agg?: Value };
  return Object.entries((op.with_columns ?? agg ?? {}) as Record<string, string>);
};

/** A description. What it names in the project is further down on the same page. */
function About({ text, graph }: { text: string; graph: FlowGraph }) {
  const anchor = (name: string, children: ReactNode) => graph.byName[name] && <a href={`#${name}`}>{children}</a>;
  return (
    <Markdown
      text={text}
      name={(name) => anchor(name, <code>{name}</code>)}
      link={(href, children) => {
        const target = linkRead(href);
        return target?.kind === "node" ? anchor(target.name, children) : null;
      }}
    />
  );
}

const Wires = ({ title, slots }: { title: string; slots: FlowNode["inputs"] }) => {
  const wired = slots.filter((slot) => slot.data);
  if (!wired.length) return null;
  return (
    <p>
      {title}{" "}
      {wired.map((slot, index) => (
        <span key={slot.port}>
          {index > 0 && ", "}
          <a href={`#${slot.data}`}>
            <code>{slot.data}</code>
          </a>
          {slot.port !== "data" && ` (${slot.port})`}
        </span>
      ))}
    </p>
  );
};

function Transform({ node }: { node: FlowNode }) {
  const { value } = node;
  const settings = Object.entries(value).filter(([name]) => !SHOWN.has(name));
  const ops = Array.isArray(value.ops) ? (value.ops as Value[]) : [];
  const text = textOf(value.query) || textOf(value.code);
  return (
    <>
      {!node.enabled && (
        <p>
          <Trans>Disabled. No build runs it.</Trans>
        </p>
      )}
      <Wires title={t`Reads`} slots={node.inputs} />
      <Wires title={t`Writes`} slots={node.outputs} />
      {ops.length > 0 && (
        <ol>
          {ops.map((op, index) => (
            <li key={index}>
              {opTitle(op)}: <code>{opSummary(op)}</code>
              {op.enabled === false && ` (${t`disabled`})`}
              {op.comment ? <p>{textOf(op.comment)}</p> : null}
              {computed(op).length > 0 && (
                <ul>
                  {computed(op).map(([name, sql]) => (
                    <li key={name}>
                      <code>
                        {name} = {textOf(sql)}
                      </code>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}
      {text && <pre>{text.trimEnd()}</pre>}
      {settings.length > 0 && (
        <table>
          <tbody>
            {settings.map(([name, setting]) => (
              <tr key={name}>
                <td>{name}</td>
                <td>{shown(setting)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function Dataset({
  node,
  schema,
  state,
}: {
  node: FlowNode;
  schema: Record<string, string>;
  state?: NodeState | undefined;
}) {
  const { value, writer } = node;
  const about = (value.columns ?? {}) as Record<string, string>;
  const checks = Array.isArray(value.checks) ? (value.checks as Value[]) : [];
  const typed = node.typed ? tableOf(value.values) : null;
  const columns = [...new Set([...Object.keys(schema), ...Object.keys(about)])];
  return (
    <>
      <p>
        {writer ? (
          <Trans>
            Written by{" "}
            <a href={`#${writer.name}`}>
              <code>{writer.name}</code>
            </a>
          </Trans>
        ) : typed ? (
          t`Typed in`
        ) : (
          t`Read`
        )}
        {node.external && (
          <>
            {writer
              ? ` ${t({ message: "to", context: "written to a connection" })} `
              : ` ${t({ message: "from", context: "read from a connection" })} `}
            <code>
              {node.foreign
                ? textOf(value.dataset)
                : `${textOf(value.connection)}/${textOf(value.path ?? value.table, "query")}`}
            </code>
          </>
        )}
        . {state?.snapshot && t`${capital(rows(state.snapshot.rows))}, built on ${moment(state.snapshot.built_at)}.`}
      </p>
      {columns.length > 0 && (
        <table>
          <tbody>
            {columns.map((name) => (
              <tr key={name}>
                <td>{name}</td>
                <td>{schema[name]}</td>
                <td>
                  <MarkdownLine text={about[name] ?? ""} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {typed && (
        <table>
          <thead>
            <tr>
              {typed.columns.map((column) => (
                <th key={column.name}>{column.name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {typed.rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, at) => (
                  <td key={at}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {checks.length > 0 && (
        <ul>
          {checks.map((check, index) => {
            const name = checkKey(check);
            return (
              <li key={index}>
                <Trans>
                  Checked: {name} <code>{shown(check[name])}</code>
                </Trans>
                {check.tolerance !== undefined && (
                  <>
                    {" "}
                    <Trans>
                      with the tolerance <code>{shown(check.tolerance)}</code>
                    </Trans>
                  </>
                )}
                {check.severity === "warn" && `, ${t`which only warns`}`}
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}

function Page({ project, env, flow, graph, check, states, picture }: Props) {
  const flows = graph.flows.filter((item) => !flow || item.file === flow);
  const nodes = ordered(graph);
  return (
    <main>
      <h1>{flow ? flowName(flow) : project}</h1>
      <p className="kind">
        {flow && <Trans>Project {project}.</Trans>}{" "}
        {t`Exported from ${env} on ${new Date().toLocaleDateString(language === "en" ? "en-GB" : language, { dateStyle: "long" })}.`}
      </p>
      {/* The canvas draws it, so nothing in it comes from outside unescaped. */}
      <figure dangerouslySetInnerHTML={{ __html: picture }} />
      {flows.map((item) => {
        const own = nodes.filter((node) => node.file === item.file);
        const count = (role: string) => own.filter((node) => node.role === role).length;
        return (
          <section key={item.file}>
            {!flow && <h2>{flowName(item.file)}</h2>}
            <p className="kind">
              <Trans>
                <Plural value={count("dataset")} one="# dataset" other="# datasets" /> and{" "}
                <Plural value={count("transform")} one="# transform" other="# transforms" />
              </Trans>
            </p>
            {item.description && <About text={item.description} graph={graph} />}
            {graph.notes
              .filter((note) => note.file === item.file && !own.some((node) => node.name === note.near))
              .map((note) => (
                <blockquote key={note.id}>{note.text}</blockquote>
              ))}
            {own.map((node) => (
              <article key={node.name}>
                <h3 id={node.name}>
                  {node.name}{" "}
                  <span className="kind">{node.role === "dataset" ? word(node.kind) : t`${node.type} transform`}</span>
                </h3>
                {textOf(node.value.description) && <About text={textOf(node.value.description)} graph={graph} />}
                {graph.notes
                  .filter((note) => note.near === node.name)
                  .map((note) => (
                    <blockquote key={note.id}>{note.text}</blockquote>
                  ))}
                {node.role === "dataset" ? (
                  <Dataset node={node} schema={check?.schemas[node.name] ?? {}} state={states[node.name]} />
                ) : (
                  <Transform node={node} />
                )}
              </article>
            ))}
          </section>
        );
      })}
    </main>
  );
}

export function documentOf(props: Props): string {
  const title = props.flow ? `${props.project}: ${flowName(props.flow)}` : props.project;
  // React would put a title element into the page that is open.
  const head = `<title>${title.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</title>`;
  return [
    "<!doctype html>",
    `<html lang="${language}">`,
    `<head><meta charset="utf-8"><meta name="viewport" content="width=device-width">${head}<style>${STYLE}</style></head>`,
    `<body>${htmlOf(<Page {...props} />)}</body>`,
    "</html>",
  ].join("\n");
}
