import type { ComponentProps } from "react";

type Props = Omit<ComponentProps<"form">, "onSubmit" | "noValidate"> & {
  form: { state: { isValid: boolean }; handleSubmit: () => Promise<void> };
};

/** The element around the fields of a form. The form checks them itself, so the browser shows no bubbles. */
export function Form({ form, ...props }: Props) {
  const submit = async (element: HTMLFormElement) => {
    // The value of a half-typed number or date is empty, so only the browser can tell that something is wrong.
    const unfinished = [...element.elements].find(
      (item): item is HTMLInputElement => item instanceof HTMLInputElement && item.validity.badInput,
    );
    if (unfinished) {
      unfinished.reportValidity();
      return;
    }
    await form.handleSubmit();
    // The errors are drawn by the next frame.
    if (!form.state.isValid) {
      requestAnimationFrame(() => element.querySelector<HTMLElement>("[aria-invalid=true]")?.focus());
    }
  };
  return (
    <form
      {...props}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    />
  );
}
