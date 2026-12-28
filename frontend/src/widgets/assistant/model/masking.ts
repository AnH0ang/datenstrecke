/** Errors and what checks found, for a model that may not see rows. Both can quote a value of a row. */

/** Words that errors are made of. Every other word could come out of a row, unless the flow has it as well. */
const COMMON = new Set(
  (
    "a an the this that these those it its is are was were be been has have had do does did done can could cannot may " +
    "must should will would not no none nor neither only also and or but if then than as at by for from in into of off " +
    "on onto out over per to too under up with within without via when while where which who what why how because " +
    "before after during until between above below again already still yet all any both each every few more most " +
    "less least newest oldest many other others same some such one two first second last next previous new old own different equal " +
    "aborted accept accepted access add added address aggregate alias allocate allocated allowed ambiguous another " +
    "answer answered apply argument arguments array attempt attribute available axis bad been binary broke broken " +
    "build built bytes call called cast catalog change changed check checks class classes client close closed code " +
    "column columns compare compute computed computing concat condition connect connected connection constraint " +
    "contain contains convert converted conversion count create created credentials current data database dataset " +
    "datatype datatypes date denied depth detail dimension disk division driver dtype dtypes duplicate duplicated " +
    "duplicates empty end ended engine enough error errors estimator exceeded execute exist exists exited expected " +
    "expression expressions failed failure feature features fetch field fields file files filter fit fitted folder " +
    "format found function get given got group handshake height host import incompatible index infinite infinity " +
    "input inputs insufficient invalid iterable job join key keys kill killed label labels large left length limit " +
    "list literal load loaded lock long mapping match matches matching memory metric mismatch missing mode model " +
    "module moved multiple name named names need needs negative nested node nothing null nulls number numbers numeric " +
    "object open operand operation operator order output outputs overflow parameter parse parsed parsing partition " +
    "passed path permission permitted pointer pool positional positive predicate primary process provide provided " +
    "python query quota range reach reached read reader received record refused refuses rejected relation remote " +
    "requested request require required requires reset resolve resource response result results return returned right " +
    "row rows run running sample samples schema schemas select sequence series server set shape should show signal " +
    "size small snapshot sort source space split sql statement step steps stop stopped storage store strict string " +
    "struct supported syntax table tables target task temporary terminated text time timed timeout timestamp " +
    "transform transforms tried true false try tuple type types unable unexpected unique unknown unsupported use used " +
    "user using valid value values variable version view violates wait width worker write writing written wrong zero " +
    "ask average builds choose day days deleted either fail fails fewer here holds hour item longer look means median " +
    "minute month never once ones page pages part parts quantile quarter say says see share smaller smallest so " +
    "statistic take takes there times together tolerance trigger usual week year " +
    "aren't can't couldn't didn't doesn't don't isn't wasn't won't " +
    "polars pandas numpy sklearn scikit learn xgboost catboost lightgbm duckdb postgres postgresql mysql oracle " +
    "parquet csv json excel delta iceberg http https ssl tls dns tcp"
  ).split(" "),
);
/** Names of types, which tell a lot about an error, also where it quotes them. */
const TYPES = new Set(
  (
    "str string bool boolean int int8 int16 int32 int64 uint8 uint16 uint32 uint64 float float32 float64 i8 i16 i32 " +
    "i64 i128 u8 u16 u32 u64 f32 f64 date datetime duration time timestamp decimal categorical enum utf8 text varchar " +
    "bigint integer double null nan nat inf list struct"
  ).split(" "),
);
/** A word, or a number with everything that divides it, such as 4,617 or 2026-12-01. A part of it would tell as much. */
const WORD = /\p{N}+(?:[.,:-]\p{N}+)+(?![\p{L}\p{N}_])|[\p{L}\p{N}_]+(?:'\p{L}+)?/gu;
/** What stands in quotes is a name or a value. An apostrophe inside a word is no quote. */
const QUOTED = /(?<![\p{L}\p{N}])(["'`])([^"'`\n]*)\1(?![\p{L}\p{N}])/gu;
const KIND = /^[A-Z][A-Za-z]*(?:Error|Exception|Warning)$/;

/** The words of texts that a model may see anyway, such as the YAML of a flow. */
export const wordsIn = (texts: string[]): Set<string> => new Set(texts.flatMap((text) => text.match(WORD) ?? []));

/** A text in which every word that could be a value is gone, and with it every number. */
export function masked(text: string, known: Set<string>): string {
  const named = (word: string) => known.has(word) || TYPES.has(word.toLowerCase());
  const quoted = text.replaceAll(QUOTED, (all: string, quote: string, inner: string) =>
    (inner.match(WORD) ?? []).every(named) ? all : `${quote}…${quote}`,
  );
  return quoted
    .replaceAll(WORD, (word, at: number) => {
      // A single letter is an article only between spaces. Elsewhere it begins a name, as in an address.
      const common =
        COMMON.has(word.toLowerCase()) && (word.length > 1 || /^\s?.(\s|$)/.test(quoted.slice(Math.max(at - 1, 0))));
      return named(word) || common || KIND.test(word) ? word : "…";
    })
    .replaceAll(/…(?:[^\p{L}\p{N}_"'`\n]*…)+/gu, "…");
}
