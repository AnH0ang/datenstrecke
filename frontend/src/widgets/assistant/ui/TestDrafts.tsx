import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { useEnvironment } from "@/entities/environment";
import { MarkdownLine, StatusBadge } from "@/shared/kit";

import type { Fixture, TestDraft } from "../model/flow-tests";
import { CellTable } from "./CellTable";
import { DraftList } from "./DraftList";

/** Every row of a fixture, exactly as it would be saved. */
const FixtureTable = ({ fixture: { port, expected, columns, rows }, alone }: { fixture: Fixture; alone: boolean }) => (
  <figure className="space-y-1">
    <figcaption className="text-xs text-muted-foreground">
      {expected ? t`Has to give` : t`Given`}
      {!alone && <span className="font-mono"> {port}</span>}
    </figcaption>
    <CellTable columns={columns.map((name) => ({ name }))} rows={rows} />
  </figure>
);

/** Flow tests that the model wrote and the engine ran. A test that fails can be right, so it is shown as well. */
export function TestDrafts({
  drafts,
  seesRows,
  unsaved,
  onAnswer,
}: {
  drafts: TestDraft[];
  /** The model may see rows, so it could have copied some. */
  seesRows: boolean;
  /** The tests ran on edits that are only on the canvas. */
  unsaved: boolean;
  onAnswer: (taken: TestDraft[]) => void;
}) {
  const { branch } = useEnvironment();
  return (
    <DraftList
      title={t`Proposed flow tests`}
      hint={
        <>
          <Trans>Are the expected rows right? The assistant worked them out, and the engine compared them.</Trans>
          {seesRows && ` ${t`This model can see rows of your data, so check that none of them stand here.`}`}
          {unsaved && ` ${t`The tests ran on your unsaved flow. Save it as well, or they can fail.`}`}
        </>
      }
      items={drafts}
      nameOf={(draft) => draft.test.name}
      isGood={(draft) => draft.passed}
      actionOf={(count) => plural(count, { one: `Save # test on ${branch}`, other: `Save # tests on ${branch}` })}
      onAnswer={onAnswer}
    >
      {({ test, protects, fixtures, passed, message }) => {
        const [given, expected] = [fixtures.filter((item) => !item.expected), fixtures.filter((item) => item.expected)];
        return (
          <>
            <div className="flex items-start justify-between gap-2">
              <p className="min-w-0 font-mono text-[0.8125rem] font-bold wrap-break-word">{test.name}</p>
              <StatusBadge tone={passed ? "success" : "destructive"}>{passed ? t`Passes` : t`Fails`}</StatusBadge>
            </div>
            <p className="wrap-break-word">
              <MarkdownLine text={protects} />
            </p>
            {given.map((fixture) => (
              <FixtureTable key={fixture.path} fixture={fixture} alone={given.length === 1} />
            ))}
            {expected.map((fixture) => (
              <FixtureTable key={fixture.path} fixture={fixture} alone={expected.length === 1} />
            ))}
            {!passed && (
              <div className="space-y-1 text-xs">
                <p>
                  <Trans>
                    Either the expected rows are wrong, or the transform is. Left is what it gives, and right is what
                    the test expects.
                  </Trans>
                </p>
                <pre className="max-h-40 overflow-auto rounded-md border bg-secondary-background p-2 font-mono whitespace-pre-wrap">
                  {message}
                </pre>
              </div>
            )}
          </>
        );
      }}
    </DraftList>
  );
}
