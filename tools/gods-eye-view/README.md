# God's Eye View inside MERLIN

The orb's God's Eye node shows https://github.com/bilawalsidhu/gods-eye-view, cloned to `C:\path\to\gods-eye-view` and served on `http://localhost:4173`, on this computer only. Never add it to the Cloudflare tunnel: its server spends whatever API keys you give it.

Its own files are unchanged. The three files in this folder are added next to them, so MERLIN's pages (`localhost:3000` and `localhost:3100`) may frame the full app and a double Esc returns to the orb. After a fresh clone, run `npm ci` there and copy these files over it, keeping their folders.

Start it:

    cd C:\path\to\gods-eye-view
    npx vite --config vite.merlin.config.js

`npm run dev` also starts it, but then it refuses to appear inside MERLIN.
