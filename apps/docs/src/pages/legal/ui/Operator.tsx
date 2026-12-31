import { CONTACT } from "@/shared/config";

/**
 * The name and the postal address, one line each. It is the home of a person, so the repository does not have it, and
 * its history would keep it for good. The build gets it from the environment.
 */
const LINES = ((import.meta.env.VITE_OPERATOR as string | undefined) ?? "").split("\n").filter((line) => line.trim());

export const Operator = () =>
  LINES.length ? (
    <address className="my-5 not-italic">
      {LINES.map((line) => (
        <span key={line} className="block">
          {line}
        </span>
      ))}
    </address>
  ) : (
    <p className="font-semibold">This build has no name and address. The variable VITE_OPERATOR holds them.</p>
  );

export const Contact = () => <a href={`mailto:${CONTACT}`}>{CONTACT}</a>;
