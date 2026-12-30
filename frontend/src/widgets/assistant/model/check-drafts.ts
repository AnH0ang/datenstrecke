/** Checks for a dataset: what the engine suggests for a model to choose from, and its choice for a person to take. */
import { type Files, type FlowNode, graphDerive, nodesCopy, nodeSet, proposalsLeft, type Value } from "@/entities/flow";
import { checkProposalList } from "@/shared/api";
import { plural } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";

import { type CheckDraft, checksDrafted, suggestionFacts } from "./checks";
import { checkedAs, type Desk, documentOf, nodeOf } from "./desk";

const checksOf = (node: FlowNode) => (Array.isArray(node.value.checks) ? (node.value.checks as Value[]) : []);

async function suggestionsOf(desk: Desk, dataset: string) {
  const path = { project: desk.project, node: dataset };
  return (await checkProposalList({ path, query: { env: desk.env }, throwOnError: true })).data.proposals;
}

export async function suggestionsRead(desk: Desk, dataset: string) {
  const node = nodeOf(desk, dataset, "dataset");
  const all = await suggestionsOf(desk, dataset);
  // The number is the place in the list of the engine, so it stays the same when somebody adds a check meanwhile.
  const open = all.flatMap((item, index) =>
    proposalsLeft([item], checksOf(node)).map((left) => [index + 1, left] as const),
  );
  return {
    dataset,
    description: textOf(node.value.description),
    suggestions: open.map(([number, item]) => suggestionFacts(number, item, desk.seesRows)),
    ...(!desk.seesRows && {
      left_out: "The rows pass each of them today. What was found in the rows must not be sent to you",
    }),
    checks_already_there: checksOf(node),
    definitions: nodesCopy(documentOf(desk).files, [dataset, ...(node.writer ? [node.writer.name] : [])]),
    ...(!all.length && {
      note: `Nothing was built for ${dataset} on ${desk.branch} yet, so nothing is known of its rows`,
    }),
  };
}

export async function checksPropose(
  desk: Desk,
  { dataset, checks: chosen }: { dataset: string; checks: { suggestion: number; reason: string; check: Value }[] },
) {
  const node = nodeOf(desk, dataset, "dataset");
  const existing = checksOf(node);
  const suggestions = (await suggestionsOf(desk, dataset)).map((item) => proposalsLeft([item], existing)[0]);
  const { drafts, problems } = checksDrafted(suggestions, chosen);
  if (problems.length) throw new Error(problems.join(". "));
  // A bound that makes no sense is an error of the flow, and the person should never get to see it.
  const errorsOf = async (files: Files) =>
    (await checkedAs(desk, files)).diagnostics
      .filter((item) => item.severity === "error" && item.node === dataset)
      .map((item) => item.message);
  const add = (files: Files, more: CheckDraft[]) => {
    const now = graphDerive(files).byName[dataset];
    return nodeSet(files, dataset, ["checks"], [...(now ? checksOf(now) : []), ...more.map((item) => item.check)]);
  };
  const { files } = documentOf(desk);
  const before = await errorsOf(files);
  const wrong = (await errorsOf(add(files, drafts))).filter((message) => !before.includes(message));
  if (wrong.length) throw new Error(wrong.join(". "));
  const taken = await desk.review("checks", drafts);
  documentOf(desk);
  if (taken.length) desk.edit((now) => add(now, taken));
  return {
    taken: `${taken.length} of ${plural(drafts.length, "check")}`,
    now_checked: taken.map((item) => item.reason),
  };
}
