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
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronsUpDownIcon, LogOutIcon, MonitorIcon, MoonIcon, SunIcon, UserIcon } from "lucide-react";
import { toast } from "sonner";

import { useSession } from "@/entities/session";
import { errorText, sessionDeleteMutation } from "@/shared/api";
import { setTheme, type Theme, useTheme } from "@/shared/lib/theme";

const initials = (name: string) =>
  name
    .split(/[\s@.]+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

export function UserMenu() {
  const { data } = useSession();
  const { theme } = useTheme();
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
          <DropdownMenuSeparator />
          <DropdownMenuLabel className="text-xs text-muted-foreground">Theme</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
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
