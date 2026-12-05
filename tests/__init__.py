# Offline unit tests for the Godot 4 asset vault forge (M7/M38).
#
# Stdlib unittest only — no pytest dependency (P37 owns dependency
# declarations). Every test uses fakes or the procedural renderer; nothing
# here touches a live Ollama, TCS, ComfyUI, or the network.
#
# Run from the repo root:
#     python3 -m unittest discover -s tests -v
