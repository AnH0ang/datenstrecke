import { CopyField } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";

/** The invitation of a person whom no e-mail could reach. Whoever gave the role passes it on. */
export const InvitationDialog = ({ link, onClose }: { link: string; onClose: () => void }) => (
  <Dialog open={link !== ""} onOpenChange={(open) => !open && onClose()}>
    <DialogContent className="sm:max-w-140">
      <DialogHeader>
        <DialogTitle>Pass on this invitation</DialogTitle>
        <DialogDescription>
          No e-mail went out. With this link, the person chooses a password and makes their account. It works once, for
          7 days. Give it to nobody else, because whoever opens it gets the account.
        </DialogDescription>
      </DialogHeader>
      <Alert>
        <AlertTitle>Copy it now</AlertTitle>
        <AlertDescription>It cannot be shown again. If you lose it, invite the person again.</AlertDescription>
      </Alert>
      {/* A server that does not know its own address leaves it out. */}
      <CopyField id="invitation" label="Invitation" text={link && new URL(link, window.location.origin).href} />
      <DialogFooter>
        <Button onClick={onClose}>Done</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
);
