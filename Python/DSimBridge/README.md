# Gymnasium adapter for DSim

`gym_env.py` exposes one Unreal bot pair as a synchronous Gymnasium environment. Unreal connects as a WebSocket client; the Python process hosts the socket. The adapter maps Gym actions `0, 1, 2` to DSim actions `TowardGoal, TowardCover, RandomMove` and returns seven normalized observation values.

Install dependencies from the repository root with `uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v` to run the bridge tests.

To use the adapter, create `DSimGymEnv` before starting the Unreal simulation. In `BP_SimManager`, configure one enabled pair with `PolicyBackendClass = DSimPythonPolicyBackend`, `bGymControlled = true`, `PolicyServerUrl = ws://127.0.0.1:8765`, `bStartOnBeginPlay = true`, and enough `EpisodesCount` for the intended run. Start the map, then call `reset()` and `step(action)` from Python. Keep Unreal ticking while these calls block. Call `close()` when finished. Do not run `server.py` on the same port.

The first `reset()` attaches to the episode Unreal has started. Later resets request the next episode. After the configured episode limit, use a higher unused `RunId` in `reset(options={"run_id": ...})`; the manager rejects an existing output directory. A Gymnasium seed currently seeds only Python's action space and does not control Unreal randomness. Transport failures and aborted episodes raise `DSimBridgeError` instead of appearing as successful terminal transitions.

This is a one-pair adapter and has no PPO training loop yet. The socket test covers two episodes, action mapping, terminal and timeout flags, and reward reconciliation; it does not replace an Unreal runtime test.
