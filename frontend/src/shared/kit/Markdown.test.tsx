import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { Markdown, MarkdownLine } from "./Markdown";

const html = (text: string, props = {}) => renderToStaticMarkup(<Markdown text={text} {...props} />);

test("HTML is shown as text, or left out on a page", () => {
  const text = "Less than <b>5</b>\n\n<img src=x onerror=alert(1)>\n\n<!-- to do -->";
  expect(html(text)).not.toMatch(/<(img|b)\b/);
  expect(html(text)).toContain("&lt;b&gt;5&lt;/b&gt;");
  expect(html(text, { page: true })).toContain("Less than 5");
  expect(html(text, { page: true })).not.toMatch(/img|to do/);
});

test("a picture is only its description", () => {
  expect(html("![A map](https://x.test/map.png)")).toMatch(/<p>A map<\/p>/);
});

test("a link never runs code, and one out of the Studio opens a new tab", () => {
  expect(html("[x](javascript:alert(1))")).not.toContain("javascript");
  expect(html("[x](https://example.com)")).toContain('<a href="https://example.com" target="_blank" rel="noreferrer">');
  // Nobody says where it leads, so it is only text.
  expect(html("[x](flows/model.yaml)")).toContain("<p>x</p>");
});

test("a name becomes a link, but not inside of another link", () => {
  const name = (text: string) => text === "orders" && <b>{text}</b>;
  const link = (href: string, children: unknown) => <i title={href}>{children as string}</i>;
  expect(html("`orders` and `other`", { name })).toContain("<b>orders</b> and <code>other</code>");
  expect(html("[`orders`](flows/a.yaml)", { name, link })).toContain('<i title="flows/a.yaml"><code>orders</code></i>');
});

test("a line has the emphasis and nothing that needs more room", () => {
  const line = renderToStaticMarkup(
    <MarkdownLine text={"# Orders\n\n- all **paid** ones\n\n[more](https://x.test)"} />,
  );
  expect(line).toContain("<strong>paid</strong>");
  expect(line).not.toMatch(/<(h1|ul|li|a|p)\b/);
});
