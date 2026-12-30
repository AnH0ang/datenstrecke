import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronsUpDownIcon, LogOutIcon, MonitorIcon, MoonIcon, PaletteIcon, SunIcon, UserIcon } from "lucide-react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, sessionDeleteMutation } from "@/shared/api";
import { type Appearance, setAppearance, useAppearance } from "@/shared/lib/appearance";
import { Avatar, AvatarFallback } from "@/shared/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";
import { SidebarMenuButton, SidebarMenuItem } from "@/shared/ui/sidebar";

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
              <UserIcon /> Account and tokens
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to="/appearance">
              <PaletteIcon /> Appearance
            </Link>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">Mode</DropdownMenuLabel>
          <DropdownMenuRadioGroup
            value={mode}
            onValueChange={(value) => setAppearance({ mode: value as Appearance["mode"] })}
          >
            <DropdownMenuRadioItem value="system">
              <MonitorIcon /> System
            </DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="light">
              <SunIcon /> Light
            </DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="dark">
              <MoonIcon /> Dark
            </DropdownMenuRadioItem>
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => signOut.mutate({})}>
            <LogOutIcon /> Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  );
}
