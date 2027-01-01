import type { OxlintConfig } from "oxlint";

export default {
  plugins: ["typescript", "react", "jsx-a11y", "import", "unicorn", "oxc"],
  jsPlugins: ["eslint-plugin-better-tailwindcss"],
  categories: { correctness: "error" },
  // The type errors of TypeScript as well, so that nothing has to run tsc.
  options: { typeAware: true, typeCheck: true },
  env: { browser: true, es2024: true },
  rules: {
    // The same check as the suggestCanonicalClasses hint of Tailwind CSS IntelliSense.
    "better-tailwindcss/enforce-canonical-classes": ["error", { collapse: false }],

    "unicorn/no-array-sort": "error",
    "unicorn/no-array-reverse": "error",
    "no-unused-vars": [
      "error",
      { argsIgnorePattern: "^_$", varsIgnorePattern: "^_$", destructuredArrayIgnorePattern: "^_$" },
    ],

    // Rules for the React Compiler, which this build does not use.
    "react/refs": "off",
    "react/purity": "off",
    "react/set-state-in-effect": "off",
    "react/incompatible-library": "off",
    "react/exhaustive-effect-dependencies": "off",

    // A dialog with one field starts in that field.
    "jsx-a11y/no-autofocus": "off",
    // Scrollable regions take the focus, so that the keyboard can scroll them.
    "jsx-a11y/no-noninteractive-tabindex": "off",
    "jsx-a11y/prefer-tag-over-role": "off",
  },
} satisfies OxlintConfig;
