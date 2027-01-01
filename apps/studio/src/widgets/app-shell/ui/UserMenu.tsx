import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  ChevronsUpDownIcon,
  LogOutIcon,
  MonitorIcon,
  MoonIcon,
  PaletteIcon,
  ServerIcon,
  SunIcon,
  UserIcon,
} from "lucide-react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, sessionDeleteMutation } from "@/shared/api";
import { type Appearance, setAppearance, useAppearance } from "@/shared/lib/appearance";
import { usageStop } from "@/shared/usage";
import { Avatar, AvatarFallback } from "@datenstrecke/ui/components/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { SidebarMenuButton, SidebarMenuItem } from "@datenstrecke/ui/components/sidebar";

const initials = (name: string) =>
  name
    .split(/[\s@.]+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

export function UserMenu() {
  const { data } = useSession();
  const mode = useAppearance((state) => state.mode);
  const client = useQueryClient();
  const signOut = useMutation({
    ...sessionDeleteMutation(),
    onSuccess: () => {
      if (data?.posthog) usageStop(data.posthog);
      client.clear();
      window.location.assign("/sign-in");
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const user = data?.user;
  if (!user) return null;
  return (
    <SidebarMenuItem>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton size="lg" tooltip={user.name}>
            <Avatar className="rounded-lg">
              <AvatarFallback className="rounded-lg text-xs">{initials(user.name)}</AvatarFallback>
            </Avatar>
            <span className="grid flex-1 text-left leading-tight">
              <span className="truncate text-sm font-bold">{user.name}</span>
              {user.name !== user.email && (
                <span className="truncate text-xs text-sidebar-foreground/75">{user.email}</span>
              )}
            </span>
            <ChevronsUpDownIcon className="ml-auto opacity-50" />
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-56" align="start" side="top">
          <DropdownMenuItem asChild>
            <Link to="/account">
              <UserIcon /> <Trans>Account and tokens</Trans>
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to="/appearance">
              <PaletteIcon /> <Trans>Appearance</Trans>
            </Link>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">
            <Trans>Mode</Trans>
          </DropdownMenuLabel>
          <DropdownMenuRadioGroup
            value={mode}
            onValueChange={(value) => setAppearance({ mode: value as Appearance["mode"] })}
          >
            <DropdownMenuRadioItem value="system">
              <MonitorIcon /> <Trans>System</Trans>
            </DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="light">
              <SunIcon /> <Trans>Light</Trans>
            </DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="dark">
              <MoonIcon /> <Trans>Dark</Trans>
            </DropdownMenuRadioItem>
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          {window.desktop && (
            <DropdownMenuItem onSelect={() => window.desktop?.servers()}>
              <ServerIcon /> <Trans>Switch server</Trans>
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => signOut.mutate({})}>
            <LogOutIcon /> <Trans>Sign out</Trans>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  );
}
