import { useSession } from "@/entities/session";
import { Form, required, useAppForm } from "@/shared/form";
import { Button } from "@/shared/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

type Props = {
  /** Whose account it will be. The link that led here says so, and nobody can change it. */
  email: string;
  pending: boolean;
  error: string | undefined;
  onSubmit: (value: { name: string; password: string }) => void;
};

/** The rest that an account needs, once a link has shown whose address it is. */
export function AccountForm({ email, pending, error, onSubmit }: Props) {
  const { data: session } = useSession();
  const form = useAppForm({
    defaultValues: { name: "", password: "" },
    onSubmit: ({ value }) => onSubmit(value),
  });
  return (
    <Form form={form}>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="email">E-mail</FieldLabel>
          <Input id="email" readOnly value={email} autoComplete="username" className="text-muted-foreground" />
        </Field>
        <form.AppField name="name" validators={{ onSubmit: required }}>
          {(field) => <field.TextField id="name" label="Name" autoComplete="name" maxLength={150} />}
        </form.AppField>
        <form.AppField name="password" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField
              id="password"
              label="Password"
              type="password"
              autoComplete="new-password"
              description="At least 8 characters"
              error={error}
            />
          )}
        </form.AppField>
        <Button type="submit" disabled={pending}>
          Create account
        </Button>
        {session?.user && (
          <FieldDescription className="text-center">
            You are signed in as {session.user.name}. This ends that session in this browser.
          </FieldDescription>
        )}
      </FieldGroup>
    </Form>
  );
}
