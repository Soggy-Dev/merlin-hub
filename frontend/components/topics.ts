"use client";

import { useEffect, useState } from "react";

/** One of the things an entry can be about, from public/topics.json. See "Topics" in README.md. */
export interface Topic { id: string; name: string; covers: string }

let list: Promise<Topic[]> | null = null;
const fetchTopics = () => (list ??= fetch("/topics.json").then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status))))).then((j) => j.topics as Topic[]).catch((e) => { list = null; throw e; }));

/** The topics, or none while they are being read. */
export function useTopics(): Topic[] {
  const [topics, setTopics] = useState<Topic[]>([]);
  useEffect(() => {
    let gone = false;
    fetchTopics().then((t) => !gone && setTopics(t), (e) => console.error("topics.json could not be read:", e));
    return () => { gone = true; };
  }, []);
  return topics;
}

export const topicName = (topics: Topic[], id: string) => topics.find((t) => t.id === id)?.name ?? id;
