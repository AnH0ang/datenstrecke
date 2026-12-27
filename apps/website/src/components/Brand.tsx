import logo from "../../../../docs/assets/logo.svg";

export function Brand() {
  return (
    <a
      href={import.meta.env.BASE_URL}
      aria-label="datenstrecke, start page"
      className="inline-flex items-center gap-2.5 text-heading font-heading"
    >
      <img src={logo} alt="" width={32} height={32} />
      datenstrecke
    </a>
  );
}
