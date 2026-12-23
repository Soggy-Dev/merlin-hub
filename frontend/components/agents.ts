"use client";

import { useEffect, useState } from "react";

/** A character of the owner's own, from public/models/mine. Everything but the file is optional. */
export interface Look {
  url: string;
  move?: string; // what it does when clicked: scythe, typing, hops, hammer, staff, float or nod
  height?: number; // metres from the floor to its name
  rim?: number; // light along its edges, 0 to 0.4, for dark cloth
  accent?: number; // how much of the cool light its pale parts take, 0 to 1
  rainbow?: boolean; // the mark runs from blue to rose
}
export const BLANK: Look = { url: "/models/guest.glb" };

/** One agent, from public/agents.json. See "Adding an agent" in README.md. */
export interface AgentInfo {
  id: string;
  name: string;
  color: string;
  /** File in public/models without .glb. "guest" is the blank hooded figure, tinted with the agent's color; "none" keeps them out of the hall. */
  model: string;
  /** Filled in here: their own character if there is one, otherwise `model`. */
  look: Look;
  access: "full" | "submit" | "read" | "local";
  /** Where the owner goes on talking with them. Only senders with an app can be answered. */
  app?: string;
  /** Which of the hall's six chairs is theirs, from the viewer's left; 0 and 1, 2 and 3, 4 and 5 sit together. Without one they stand between the chairs. */
  chair?: number;
  /** "table": an object on the table (GitHub's ledger) rather than a member with a seat. */
  place?: "table";
  /** Their entries come by raven instead of through the door, and are marked as unverified: posts from X, for example. */
  raven?: boolean;
}

let looks: Promise<Record<string, Look>> | null = null;
export const fetchLooks = () => (looks ??= fetch("/hall/characters").then((r) => (r.ok ? r.json() : {}) as Promise<Record<string, Look>>).catch((): Record<string, Look> => ({})));
/** The character of someone who is not on the list of agents (Gemma), or null while it is being looked up. */
export function useLook(name: string): Look | null {
  const [look, setLook] = useState<Look | null>(null);
  useEffect(() => { let gone = false; void fetchLooks().then((l) => !gone && setLook(l[name] ?? BLANK)); return () => { gone = true; }; }, [name]);
  return look;
}

let list: Promise<AgentInfo[]> | null = null;
const fetchAgents = () =>
  (list ??= Promise.all([fetch("/agents.json").then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status))))), fetchLooks()]).then(([j, looks]) =>
    (j.agents as AgentInfo[]).map((a) => ({ ...a, look: (a.model !== "none" && looks[a.id.toLowerCase()]) || { url: `/models/${a.model}.glb` } }))).catch((e) => { list = null; throw e; }));

/** The members, or null while they are being read. An unreadable list gives an empty table rather than a broken page. */
export function useAgents(): AgentInfo[] | null {
  const [agents, setAgents] = useState<AgentInfo[] | null>(null);
  useEffect(() => {
    let gone = false;
    fetchAgents().then((a) => !gone && setAgents(a), (e) => { console.error("agents.json could not be read:", e); if (!gone) setAgents([]); });
    return () => { gone = true; };
  }, []);
  return agents;
}

export const nameIn = (agents: AgentInfo[] | null, id: string) => (id === "USER" ? "you" : id === "INBOX" ? "the inbox" : agents?.find((a) => a.id === id)?.name ?? "an unknown sender");
