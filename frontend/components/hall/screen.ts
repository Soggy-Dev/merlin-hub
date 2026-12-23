/** What the owner is looking at, for "that one". Only ids and addresses: the briefing looks them up itself and trusts none of them. */
export const SCREEN: { entry: string; board: string; vault: boolean; piece: string; symbol: string; list: boolean; article: string; clicked: number } = { entry: "", board: "", vault: false, piece: "", symbol: "", list: false, article: "", clicked: 0 };
export const onScreen = () => { const { clicked, article, ...s } = SCREEN; return { ...s, article: Date.now() - clicked < 600_000 ? article : "" }; };
