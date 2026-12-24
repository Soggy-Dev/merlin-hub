"""One module per way to a model. None of them holds a model name, a path or an address: those come from config/merlin.toml.
Prompts go in through stdin or a request body, never on a command line, and no shell is ever started."""
