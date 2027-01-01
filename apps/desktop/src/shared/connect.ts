/** Why a server cannot be opened. */
export type Problem = {
  /** What somebody has typed, or the server from the list. */
  address: string;
  kind: "invalid" | "insecure" | "unreachable" | "certificate" | "redirected" | "failing" | "foreign";
  /** What the network says about it, such as `ERR_NAME_NOT_RESOLVED`. */
  detail: string;
};

/** What the connect window shows. */
export type Connect = {
  /** The addresses of the servers, the one that was used last first. */
  servers: string[];
  /** Those of them that have a window. */
  open: string[];
  /** The server that is asked right now. */
  opening: string | null;
  problem: Problem | null;
};

/** What the preload script gives to the connect window. */
export type ConnectBridge = {
  state: () => Promise<Connect>;
  onState: (listener: (state: Connect) => void) => () => void;
  open: (address: string) => void;
  /** Forget a server without a window, and sign out there on this computer. */
  remove: (server: string) => void;
};
