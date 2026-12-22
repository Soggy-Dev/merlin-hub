"use client";

import { useEffect, useState } from "react";

/** One member of the Round Table, from public/agents.json. See "Adding an agent" in README.md. */
export interface AgentInfo {
  id: string;
  name: string;
  color: string;
  /** File in public/models without .glb. "guest" is the hooded stand-in, tinted with the agent's color; "none" keeps them out of the hall. */
  model: string;
  access: "full" | "submit" | "read" | "local";
  /** Which of the hall's six chairs is theirs, from the viewer's left; 0 and 1, 2 and 3, 4 and 5 sit together. Without one they stand between the chairs. */
  chair?: number;
  /** "table": an object on the table (GitHub's ledger) rather than a member with a seat. */
  place?: "table";
}

let list: Promise<AgentInfo[]> | null = null;
const fetchAgents = () =>
  (list ??= fetch("/agents.json").then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status))))).then((j) => j.agents as AgentInfo[]).catch((e) => { list = null; throw e; }));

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
