from dataclasses import dataclass

Json = dict


@dataclass(frozen=True)
class Engine:
    name: str
    processes: tuple[str, ...]
    status_url: str | None = None
    loaded_url: str | None = None
    hint: str = ""


OLLAMA = "http://localhost:11434"

ENGINES: tuple[Engine, ...] = (
    Engine(
        "ollama",
        ("ollama serve", "ollama_runner"),
        f"{OLLAMA}/api/version",
        f"{OLLAMA}/api/ps",
        "ollama serve",
    ),
    Engine("omlx", ("omlx",), None, None, ""),
    Engine("vmlx", ("vmlx",), None, None, ""),
    Engine("mlx_lm", ("mlx_lm.server",), None, None, ""),
    Engine("mlx_serve", ("mlx-serve", "mlx_serve"), None, None, ""),
    Engine("mtplx", ("mtplx",), None, None, ""),
    Engine("splash", ("splash",), None, None, ""),
    Engine("strata", ("strata",), None, None, ""),
    Engine("lm_studio", ("lm studio", "lmstudio", "lms server"), None, None, ""),
    Engine("llama_cpp", ("llama-server",), None, None, "llama-server"),
)
