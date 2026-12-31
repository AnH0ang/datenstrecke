import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { CopyField } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";

/** The invitation of a person whom no e-mail could reach. Whoever gave the role passes it on. */
export const InvitationDialog = ({ link, onClose }: { link: string; onClose: () => void }) => (
  <Dialog open={link !== ""} onOpenChange={(open) => !open && onClose()}>
    <DialogContent className="sm:max-w-140">
      <DialogHeader>
        <DialogTitle>
          <Trans>Pass on this invitation</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>
            No e-mail went out. With this link, the person chooses a password and makes their account. It works once,
            for 7 days. Give it to nobody else, because whoever opens it gets the account.
          </Trans>
        </DialogDescription>
      </DialogHeader>
      <Alert>
        <AlertTitle>
          <Trans>Copy it now</Trans>
        </AlertTitle>
        <AlertDescription>
          <Trans>It cannot be shown again. If you lose it, invite the person again.</Trans>
        </AlertDescription>
      </Alert>
      {/* A server that does not know its own address leaves it out. */}
      <CopyField id="invitation" label={t`Invitation`} text={link && new URL(link, window.location.origin).href} />
      <DialogFooter>
        <Button onClick={onClose}>
          <Trans>Done</Trans>
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
);
