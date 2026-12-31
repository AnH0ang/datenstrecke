import { create } from "zustand";

/** What the assistant shall do next: say why a step of a run failed, or follow a request to change the flow. */
export type Handover = { project: string; env: string } & (
  | { run: string; /** Empty when the run failed before its first step. */ step: string }
  | { text: string; /** Whether it goes on with the last chat, and does not begin another one. */ goesOn: boolean }
);

type State = {
  waiting: Handover | null;
  hand: (handover: Handover) => void;
  taken: () => void;
};

/**
 * A question on its way to the chat beside the canvas, from another page, another branch or another pane. It is not in the address, because
 * nobody should send something to a language model by opening a link.
 */
export const useHandover = create<State>((set) => ({
  waiting: null,
  hand: (waiting) => set({ waiting }),
  taken: () => set({ waiting: null }),
}));
