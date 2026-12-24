"""Run unchanged C++ policy episodes and verify explicit difficulty pair scope."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import time
import zipfile
from pathlib import Path
from benchmark_contract import episode_budgets, episode_seeds, validate_time_scale, hardware_metadata
from simulation_clock_contract import validate_fixed_clock_summary

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")


def validate_tactical_hybrid_geometry(lines, candidate: dict, arenas: int, episodes: int, budgets=None,
                                      fixed_workload: bool = False) -> None:
    geometry = [line for line in lines if '[TacticalHybridV1Geometry]' in line]
    expected_geometry = sum(budgets) if budgets else arenas * episodes
    if not fixed_workload and len(geometry) != expected_geometry:
        raise RuntimeError(f'Tactical Hybrid V1 expected {expected_geometry} geometry records, got {len(geometry)}')
    for pair in candidate['pairs'][:arenas]:
        expected = f"pair={pair['pair_index']} cover={pair['candidate_cover_actor']} "
        matched = [line for line in geometry if expected in line]
        if (len(matched) < 1 if fixed_workload else len(matched) != (budgets[pair['pair_index']] if budgets else episodes)) or any(not all(token in line for token in
            ('projected=1', 'cover_path=1', 'exit_path=1', f"sight_hit={pair['candidate_cover_actor']}"))
            for line in matched):
            raise RuntimeError(f"Tactical Hybrid V1 pair {pair['pair_index']} failed runtime geometry evidence")


def valid_hybrid_pilot(args) -> bool:
    arenas = (4 if getattr(args, 'hybrid_goalonly_four_arena_pilot', False) else
              2 if getattr(args, 'hybrid_goalonly_two_arena_pilot', False) else 1)
    return (args.shared_q and args.benchmark_arenas == args.pair_limit == arenas and
            args.goal_only and args.fixed_simulation_fps == 60 and args.sync_episodes == 1 and
            args.sync_transitions is None and args.fixed_actions is None and args.shared_q_total_actions is None and
            args.shared_q_evaluation_checkpoint is None and not args.shared_q_scripted_control and
            args.deterministic_bt_service and args.quantize_fixed_timers and
            args.quantize_nav_block_detection and args.trace_fixed_steps and
            args.max_fps in (None, 0) and 1 <= args.episodes <= 10)


def valid_tactical_medium_fixed_pilot(args) -> bool:
    """Guard the historical one-arena profile or the narrow versioned multi-arena probe."""
    hybrid_v1 = getattr(args, 'tactical_hybrid_v1_sharedq', False)
    hybrid_30 = getattr(args, 'tactical_hybrid_v1_30_pilot', False)
    insights_eight = getattr(args, 'final_insights_eight', False)
    overnight = getattr(args, 'thesis_overnight_300', False)
    overnight_single = (2,) if args.episodes == 2 else (10, 25, 50, 100, 150, 200, 250, 300)
    overnight_hybrid = (3, 7, 13, 25, 38, 50, 63, 75)
    boundary_checkpoints = getattr(args, 'shared_q_episode_checkpoint_targets', None) == (60, 120)
    episode_checkpoints = getattr(args, 'shared_q_episode_checkpoints', None) in (((1,), (1, 2), (30,), (15,), (8,),
        (4,) if insights_eight else (), (2,) if insights_eight else (), overnight_hybrid) if hybrid_v1 else ((2, 5), (10, 30), overnight_single))
    frozen_evaluation = args.shared_q_evaluation_checkpoint is not None
    budget_mode = (args.shared_q_total_actions is not None and
                   1 <= args.shared_q_total_actions <= 120 and not boundary_checkpoints and
                   not episode_checkpoints and not frozen_evaluation)
    checkpoint_mode = (args.shared_q_total_actions is None and boundary_checkpoints and
                       not episode_checkpoints and not frozen_evaluation and
                       4 <= args.episodes <= 5 and args.exact_episode_limit)
    episode_mode = (args.shared_q_total_actions is None and not boundary_checkpoints and
                    episode_checkpoints and not frozen_evaluation and
                    args.episodes == args.shared_q_episode_checkpoints[-1] and args.exact_episode_limit)
    evaluation_mode = (args.shared_q_total_actions is None and not boundary_checkpoints and
                       not episode_checkpoints and frozen_evaluation and
                       1 <= args.episodes <= 5 and args.exact_episode_limit)
    return (args.hybrid_tactical_medium_pilot and args.shared_q and
            args.benchmark_arenas == args.pair_limit and
            args.benchmark_arenas in ((1, 2, 4) if hybrid_v1 else (1,)) and not args.goal_only and
            args.difficulty == 'Medium' and args.difficulty_pairs == ','.join(map(str, range(args.benchmark_arenas))) and
            args.fixed_simulation_fps == 60 and args.time_scale == 1 and
            args.max_fps in (None, 0) and args.sync_episodes == 1 and
            args.sync_transitions is None and args.fixed_actions is None and
            ((episode_mode or evaluation_mode) if hybrid_v1 else (budget_mode or checkpoint_mode or episode_mode or evaluation_mode)) and
            not args.shared_q_scripted_control and
            args.seeded_training_rng and args.all_pairs_rl and args.reward_version == 2 and
            args.observation_version == 2 and args.stable_cover and
            args.drone_physical_collision and args.autonomous_hornbeam_probe and
            args.drone_local_avoidance_probe and args.autonomous_cover_attack_probe and
            args.autonomous_exposed_route_probe and args.trace_navigation and
            args.tactical_goal_v2 and args.tactical_goal_distance_cm == 3000 and
            args.tactical_lateral_offset_cm == 600 and args.tactical_bot_speed == -1 and
            args.attack_dive_version == 2 and args.attack_v2_horizon == 1.5 and
            args.attack_v2_correction == 0.1 and args.attack_v2_turn_rate == 180 and
            args.attack_v2_duration == 3 and args.attack_v2_aim_offset_z == -32 and
            args.deterministic_bt_service and args.quantize_fixed_timers and
            args.quantize_nav_block_detection and args.trace_fixed_steps and
            1 <= args.episodes <= (300 if overnight else 30) and
            (not overnight or (args.fixed_clock_mode == 'paced' and args.episodes in (2, 75, 300) and
             args.shared_q_episode_checkpoints == (overnight_hybrid if hybrid_v1 else overnight_single) and
             (args.tactical_hybrid_v1_30_pilot is False))) and
            (not hybrid_v1 or (args.parallel_seed_interleave and
                (insights_eight and args.total_episodes == 8 and args.fixed_clock_mode == 'paced' and
                 args.episodes == {1: 8, 2: 4, 4: 2}[args.benchmark_arenas] and
                 args.shared_q_episode_checkpoints == (args.episodes,) and not hybrid_30 and not overnight or
                 not insights_eight and args.total_episodes == args.benchmark_arenas * args.episodes and args.episodes in (1, 2) and not hybrid_30 or
                 hybrid_30 and args.total_episodes == 30 and
                 {1: (30,), 2: (15, 15), 4: (8, 8, 7, 7)}[args.benchmark_arenas] == tuple(episode_budgets(30, args.benchmark_arenas)) and
                 args.episodes == {1: 30, 2: 15, 4: 8}[args.benchmark_arenas] or
                 overnight and args.benchmark_arenas == 4 and args.total_episodes == 300 and args.episodes == 75))))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--pair-limit", type=int, default=1)
    parser.add_argument("--difficulty", choices=("Easy", "Medium", "Hard", "CoverTest"))
    parser.add_argument("--difficulty-pairs", default="0")
    parser.add_argument("--drone-offset-x", type=float, help="Opt-in Medium drone spawn X offset in cm")
    parser.add_argument("--intermediate-threat", action="store_true", help="Opt-in one-arena Medium control with 3800/7000 cm goals and active drone")
    parser.add_argument("--scenario-seed", type=int, default=5000)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--nav-audit", action="store_true")
    parser.add_argument("--drone-physical-collision", action="store_true", help="Diagnostic opt-in root blocking against WorldStatic")
    parser.add_argument("--drone-collision-trace", action="store_true", help="Log requested/applied swept drone motion and contacts")
    parser.add_argument("--autonomous-hornbeam-probe", action="store_true", help="Opt-in real-trunk spawn for a StateTree-controlled drone")
    parser.add_argument("--drone-local-avoidance-probe", action="store_true", help="Opt-in nearby swept detour candidates for the real-trunk probe")
    parser.add_argument("--autonomous-cover-attack-probe", action="store_true", help="Opt-in close, slow-bot cover/reacquisition scenario with real StateTree")
    parser.add_argument("--autonomous-exposed-route-probe", action="store_true", help="Opt-in exposed bot route diagnostic across the real Hornbeam")
    parser.add_argument("--tactical-goal-v2", action="store_true", help="Opt-in reachable near-side tactical goal with path-following local targets")
    parser.add_argument("--tactical-goal-distance-cm", type=float, default=1200.0)
    parser.add_argument("--tactical-bot-speed", type=float, help="Diagnostic speed: -1 keeps Blueprint speed, 0 stationary, otherwise cm/s")
    parser.add_argument("--tactical-lateral-offset-cm", type=float, default=0.0, help="Diagnostic route offset from Hornbeam in Y")
    parser.add_argument("--attack-dive-audit", action="store_true", help="Log StateTree attack start and physical miss geometry")
    parser.add_argument("--tactical-sight-audit", action="store_true", help="Log sampled ECC_Visibility blocker actor/component for tactical route screening")
    parser.add_argument("--attack-dive-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--attack-v2-horizon", type=float, default=1.5)
    parser.add_argument("--attack-v2-correction", type=float, default=0.1)
    parser.add_argument("--attack-v2-turn-rate", type=float, default=180.0)
    parser.add_argument("--attack-v2-duration", type=float, default=3.0)
    parser.add_argument("--attack-v2-aim-offset-z", type=float, default=-32.0)
    parser.add_argument("--drone-crash-probe", action="store_true", help="Run the opt-in physical tagged-wall contact automation in the game world")
    parser.add_argument("--drone-map-probe", choices=("Cover", "Trunk", "Floor"), help="Run actual map-actor collision probe")
    parser.add_argument("--drone-attack-probe", choices=("Stale", "Blocked", "CoverBlocked", "TrunkBlocked", "CoverExit", "Exposed"), help="Run opt-in attack dive integrity probe")
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--editor-demo-mode", choices=("SingleIndependent", "FourIndependent", "SharedQ", "FrozenSharedQ"),
                        help="Opt-in Simulation Manager Details preset smoke; does not change L_TestMap")
    parser.add_argument("--editor-demo-clock", choices=("Ordinary", "Paced", "Uncapped"), default="Ordinary")
    parser.add_argument("--editor-demo-arena-count", type=int, choices=(1, 2, 4), default=4)
    parser.add_argument("--editor-demo-sync-episodes", type=int, default=1)
    parser.add_argument("--independent-reference-arena-count", type=int, choices=(4,))
    parser.add_argument("--editor-demo-checkpoint", type=Path)
    parser.add_argument("--time-scale", type=float, default=10.0)
    parser.add_argument("--save-training", action="store_true")
    parser.add_argument("--double-q", action="store_true")
    parser.add_argument("--algorithm-source", type=int, choices=(0, 1, 2, 3))
    parser.add_argument("--tactical-tabular-td-v1", action="store_true", help="Opt-in recorded-Observation-v2 TD learner on frozen Pair 0 tactical route")
    parser.add_argument("--tactical-tabular-sarsa-v1", action="store_true", help="Opt-in recorded-Observation-v2 SARSA learner on frozen Pair 0 tactical route")
    parser.add_argument("--tactical-tabular-double-q-v1", action="store_true", help="Opt-in dual-table Double Q learner on frozen Pair 0 tactical route")
    parser.add_argument("--tactical-tabular-episodic-v1", action="store_true", help="Opt-in complete-return Episodic learner on frozen Pair 0 tactical route")
    parser.add_argument("--tactical-state-encoding-version", type=int, choices=(1, 2, 3, 4, 5), default=1,
                        help="Opt-in tactical tabular state encoding; historical default is v1")
    parser.add_argument("--tactical-decision-trace", action="store_true", help="Log exact tactical decision observation, state, Q values and action identity")
    parser.add_argument("--tactical-tabular-timeout-probe", action="store_true", help="Separate one-episode real-world-timer diagnostic with slow bot and inactive drone")
    parser.add_argument("--four-tabular-tactical-pilot", action="store_true", help="Guarded predeclared ten-natural-episode four-method comparison")
    parser.add_argument("--four-tabular-tactical-400-v3", action="store_true", help="Guarded 400 cm/s ten-episode four-method comparison")
    parser.add_argument("--four-tabular-tactical-400-30-v1", action="store_true", help="Guarded 400 cm/s thirty-natural-episode stability study")
    parser.add_argument("--four-tabular-state-v1-v2", action="store_true", help="Guarded 400 cm/s ten-episode paired state-encoding comparison")
    parser.add_argument("--four-tabular-state-v1-v2-protocol2", action="store_true", help="Guarded corrected-source paired state comparison")
    parser.add_argument("--four-tabular-feature-ablation-v1", action="store_true",
                        help="Guarded ten-episode A/B/C/D tactical feature ablation")
    parser.add_argument("--four-tabular-speed-sweep", action="store_true", help="Guarded scripted one-episode Tactical Medium V2 speed diagnostic")
    parser.add_argument("--memory-audit", action="store_true")
    parser.add_argument("--suspend-output-log-history", action="store_true")
    parser.add_argument("--memory-headroom-gb", type=float, default=0)
    parser.add_argument("--process-commit-limit-gb", type=float, default=0)
    parser.add_argument("--only-pair", type=int)
    parser.add_argument("--reward-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--observation-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--stable-cover", action="store_true")
    parser.add_argument("--config-sha256")
    parser.add_argument("--checkpoint-identity")
    parser.add_argument("--resume-checkpoint", type=Path)
    parser.add_argument("--evaluation-table", type=Path)
    parser.add_argument("--all-pairs-rl", action="store_true")
    parser.add_argument("--benchmark-arenas", type=int, choices=range(1, 17))
    parser.add_argument("--total-episodes", type=int)
    parser.add_argument('--fixed-actions', type=int, help='Exact total executed-action budget across physical arenas')
    parser.add_argument("--scripted-policy", choices=('TowardGoal', 'TowardCover', 'Cycle', 'CoverThenGoal', 'Random'))
    parser.add_argument("--diagnostic-time-scale", action='store_true', help='Explicitly permit unvalidated accelerated physics')
    parser.add_argument('--goal-only',action='store_true')
    parser.add_argument('--insights-trace', action='store_true', help='Capture UE CPU/frame/bookmark trace for a short diagnostic run')
    parser.add_argument('--max-fps', type=int, help='Opt-in t.MaxFPS cap; 0 requests uncapped rendering')
    parser.add_argument('--fixed-simulation-fps', type=int, help='Opt-in UE fixed logical timestep; runs without real-time pacing')
    parser.add_argument('--fixed-clock-mode', choices=('paced', 'uncapped'), default='uncapped')
    parser.add_argument('--trace-fixed-steps', action='store_true', help='Opt-in per-world-step actor/AI/transition trace')
    parser.add_argument('--trace-navigation', action='store_true', help='Opt-in AI MoveTo/path-following event log')
    parser.add_argument('--quantize-nav-block-detection', action='store_true', help='Opt-in fixed-clock path-following block sample boundary')
    parser.add_argument('--fixed-timeout-probe', action='store_true', help='Opt-in stationary GoalOnly probe of the 65 s world-timer boundary')
    parser.add_argument('--fixed-training-pilot', action='store_true', help='Opt-in single-pair fixed-clock tabular training/evaluation pilot')
    parser.add_argument('--shared-q', action='store_true', help='Opt-in central Q learner for physical arenas')
    parser.add_argument('--hybrid-goalonly-pilot', action='store_true', help='Narrow one-arena fixed-60-Hz shared-Q episode-barrier compatibility probe')
    parser.add_argument('--hybrid-goalonly-two-arena-pilot', action='store_true', help='Narrow two-arena GoalOnly fixed-60-Hz shared-Q compatibility probe')
    parser.add_argument('--hybrid-goalonly-four-arena-pilot', action='store_true', help='Narrow four-arena GoalOnly fixed-60-Hz shared-Q compatibility probe')
    parser.add_argument('--hybrid-tactical-medium-pilot', action='store_true', help='Narrow one-arena frozen Tactical Medium V2 fixed-60-Hz shared-Q training probe')
    parser.add_argument('--tactical-hybrid-v1-qualify', action='store_true', help='One natural episode per arena using the versioned candidate covers; scripted physical qualification only')
    parser.add_argument('--tactical-hybrid-v1-sharedq', action='store_true', help='Narrow 1/2/4-arena fixed-60-Hz shared-Q Medium correctness probe after physical qualification')
    parser.add_argument('--tactical-hybrid-v1-30-pilot', action='store_true', help='Predeclared 30-total-natural-episode paced shared-Q Medium pilot')
    parser.add_argument('--final-insights-eight', action='store_true', help='Opt-in final profiler: eight total natural shared-Q episodes across 1/2/4 arenas')
    parser.add_argument('--thesis-overnight-300', action='store_true', help='Guarded paced natural-episode thesis batch; 2-episode smoke or 300-episode run')
    parser.add_argument('--tactical-hybrid-v1-fixed-workload', action='store_true', help='Guarded Tactical Hybrid V1 scripted fixed-action workload')
    parser.add_argument('--shared-q-scripted-control', action='store_true', help='Diagnostic fixed TowardGoal action choice with real shared-Q updates')
    parser.add_argument('--shared-q-action-audit', action='store_true', help='Log selected shared-Q state, Q values, action and cover observation')
    parser.add_argument('--sync-transitions', type=int, help='Per-arena accepted-transition interval')
    parser.add_argument('--sync-episodes', type=int, help='Per-arena completed-episode interval')
    parser.add_argument('--shared-q-alpha', type=float, default=0.3)
    parser.add_argument('--shared-q-gamma', type=float, default=0.95)
    parser.add_argument('--shared-q-epsilon', type=float, default=0.2)
    parser.add_argument('--shared-q-state-version', type=int, choices=(1, 2), default=1)
    parser.add_argument('--shared-q-evaluation-checkpoint', type=Path)
    parser.add_argument('--shared-q-total-actions', type=int, help='Exact accepted-action budget across shared-Q collectors')
    parser.add_argument('--shared-q-episode-checkpoint-targets', type=lambda value: tuple(int(x) for x in value.split(',')),
                        help='Episode-boundary snapshots near committed-update targets; tactical pilot supports 60,120')
    parser.add_argument('--shared-q-episode-checkpoints', type=lambda value: tuple(int(x) for x in value.split(',')),
                        help='Published natural-episode snapshots; tactical pilot supports 2,5')
    parser.add_argument('--deterministic-bt-service', action='store_true', help='Opt-in fixed RL decision-service interval')
    parser.add_argument('--quantize-fixed-timers', action='store_true', help='Avoid 1/60 s float ties in fixed-clock world timers')
    parser.add_argument("--seeded-training-rng", action="store_true")
    parser.add_argument("--parallel-seed-interleave", action="store_true")
    parser.add_argument("--disable-performance-monitoring", action="store_true")
    parser.add_argument("--exact-episode-limit", action="store_true")
    args = parser.parse_args()
    fixed_collision_probe = (args.fixed_simulation_fps == 60 and args.scripted_policy == 'TowardGoal' and
                             args.fixed_actions is not None and args.shared_q is False)
    tactical_tabular_probe = any((args.tactical_tabular_td_v1, args.tactical_tabular_sarsa_v1,
                                  args.tactical_tabular_double_q_v1, args.tactical_tabular_episodic_v1))
    if args.tactical_state_encoding_version != 1 and not tactical_tabular_probe:
        parser.error('Non-default tactical state encoding requires one tactical tabular algorithm')
    if args.tactical_decision_trace and not tactical_tabular_probe:
        parser.error('Tactical decision trace requires one tactical tabular algorithm')
    if args.four_tabular_speed_sweep:
        sweep_path = ROOT / 'Python/DSimBridge/configs/four_tabular_speed_sweep_v1.json'
        sweep = json.loads(sweep_path.read_text(encoding='utf-8'))
        sweep_hash = hashlib.sha256(sweep_path.read_bytes()).hexdigest().upper()
        if (args.config_sha256 != sweep_hash or args.tactical_bot_speed not in sweep['speeds_cm_s'] or
            args.scripted_policy not in sweep['controls'] or args.scenario_seed != sweep['stage1_episode_seed'] or
            args.episodes != 1 or args.benchmark_arenas != args.pair_limit or args.pair_limit != 1 or
            not args.all_pairs_rl or args.only_pair is not None or args.save_training or args.shared_q or
            tactical_tabular_probe or args.difficulty != 'Medium' or args.difficulty_pairs != '0' or
            args.time_scale != 1 or args.fixed_simulation_fps != 60 or args.fixed_clock_mode != 'paced' or
            args.reward_version != 2 or args.observation_version != 2 or not args.stable_cover or
            not args.drone_physical_collision or not args.autonomous_hornbeam_probe or
            not args.drone_local_avoidance_probe or not args.autonomous_cover_attack_probe or
            not args.autonomous_exposed_route_probe or not args.tactical_goal_v2 or
            args.tactical_goal_distance_cm != 3000 or args.tactical_lateral_offset_cm != 600 or
            args.attack_dive_version != 2 or not args.deterministic_bt_service or
            not args.quantize_fixed_timers or not args.quantize_nav_block_detection or
            not args.exact_episode_limit or not args.trace_fixed_steps or not args.trace_navigation or
            hashlib.sha256((ROOT / sweep['map']).read_bytes()).hexdigest().upper() != sweep['map_sha256'] or
            hashlib.sha256((ROOT / sweep['scenario_config']).read_bytes()).hexdigest().upper() != sweep['scenario_sha256']):
            parser.error('Four-tabular speed sweep requires the frozen one-pair scripted physical profile')
    if args.four_tabular_tactical_pilot:
        pilot_config = ROOT / 'Python/DSimBridge/configs/four_tabular_tactical_v1.json'
        pilot_hash = hashlib.sha256(pilot_config.read_bytes()).hexdigest().upper()
        if (not tactical_tabular_probe or args.episodes != 10 or args.scenario_seed not in (16020, 16021, 16022) or
            not args.save_training or args.evaluation_table is not None or args.drone_crash_probe or
            args.tactical_tabular_timeout_probe or args.tactical_state_encoding_version != 1 or
            args.config_sha256 != pilot_hash):
            parser.error('Four-tabular pilot requires the frozen ten-episode training profile and matching configuration SHA-256')
    if args.four_tabular_tactical_400_v3:
        pilot_path = ROOT / 'Python/DSimBridge/configs/four_tabular_tactical_400_v3.json'
        pilot = json.loads(pilot_path.read_text(encoding='utf-8'))
        if (not tactical_tabular_probe or args.episodes != 10 or args.scenario_seed not in pilot['training_seeds'] or
            not args.save_training or args.evaluation_table is not None or args.drone_crash_probe or
            args.tactical_tabular_timeout_probe or args.tactical_bot_speed != 400 or args.tactical_state_encoding_version != 1 or
            args.config_sha256 != hashlib.sha256(pilot_path.read_bytes()).hexdigest().upper() or
            hashlib.sha256((ROOT / pilot['map']).read_bytes()).hexdigest().upper() != pilot['map_sha256'] or
            hashlib.sha256((ROOT / pilot['scenario_config']).read_bytes()).hexdigest().upper() != pilot['scenario_sha256']):
            parser.error('Four-tabular 400 v3 requires its frozen ten-episode physical profile')
    if args.four_tabular_tactical_400_30_v1:
        study_path = ROOT / 'Python/DSimBridge/configs/four_tabular_tactical_400_30_v1.json'
        study = json.loads(study_path.read_text(encoding='utf-8'))
        if (not tactical_tabular_probe or args.episodes != 30 or args.scenario_seed not in study['training_seeds'] or
            not args.save_training or args.evaluation_table is not None or args.resume_checkpoint is not None or
            args.drone_crash_probe or args.tactical_tabular_timeout_probe or args.tactical_bot_speed != 400 or args.tactical_state_encoding_version != 1 or
            args.config_sha256 != hashlib.sha256(study_path.read_bytes()).hexdigest().upper() or
            hashlib.sha256((ROOT / study['map']).read_bytes()).hexdigest().upper() != study['map_sha256'] or
            hashlib.sha256((ROOT / study['scenario_config']).read_bytes()).hexdigest().upper() != study['scenario_sha256']):
            parser.error('Four-tabular 400 thirty-v1 requires its fresh thirty-episode physical profile')
    if args.four_tabular_state_v1_v2 or args.four_tabular_state_v1_v2_protocol2:
        study_path = ROOT / ('Python/DSimBridge/configs/four_tabular_state_v1_v2_400_v2.json' if
                             args.four_tabular_state_v1_v2_protocol2 else
                             'Python/DSimBridge/configs/four_tabular_state_v1_v2_400_v1.json')
        study = json.loads(study_path.read_text(encoding='utf-8'))
        if (not tactical_tabular_probe or args.episodes != 10 or args.scenario_seed not in study['training_seeds'] or
            not args.save_training or args.evaluation_table is not None or args.resume_checkpoint is not None or
            args.drone_crash_probe or args.tactical_tabular_timeout_probe or args.tactical_bot_speed != 400 or
            args.tactical_state_encoding_version not in study['state_encoding_versions'] or
            not args.tactical_decision_trace or
            args.config_sha256 != hashlib.sha256(study_path.read_bytes()).hexdigest().upper() or
            hashlib.sha256((ROOT / study['map']).read_bytes()).hexdigest().upper() != study['map_sha256'] or
            hashlib.sha256((ROOT / study['scenario_config']).read_bytes()).hexdigest().upper() != study['scenario_sha256']):
            parser.error('Four-tabular state comparison requires its frozen ten-episode physical profile')
    if args.four_tabular_feature_ablation_v1:
        study_path = ROOT / 'Python/DSimBridge/configs/four_tabular_feature_ablation_v1.json'
        study = json.loads(study_path.read_text(encoding='utf-8'))
        if (not (args.tactical_tabular_td_v1 or args.tactical_tabular_double_q_v1) or
            args.tactical_tabular_sarsa_v1 or args.tactical_tabular_episodic_v1 or
            args.episodes != 10 or args.scenario_seed not in study['training_seeds'] or
            not args.save_training or args.evaluation_table is not None or args.resume_checkpoint is not None or
            args.drone_crash_probe or args.tactical_tabular_timeout_probe or args.tactical_bot_speed != 400 or
            args.tactical_state_encoding_version not in (1, 3, 4, 5) or not args.tactical_decision_trace or
            args.config_sha256 != hashlib.sha256(study_path.read_bytes()).hexdigest().upper() or
            hashlib.sha256((ROOT / study['map']).read_bytes()).hexdigest().upper() != study['map_sha256'] or
            hashlib.sha256((ROOT / study['scenario_config']).read_bytes()).hexdigest().upper() != study['scenario_sha256']):
            parser.error('Feature ablation requires its frozen ten-episode physical profile')
    if args.tactical_tabular_timeout_probe and (not tactical_tabular_probe or args.episodes != 1 or
                                               args.drone_crash_probe or not args.save_training):
        parser.error('Tactical timeout probe requires one training episode with one tactical tabular learner')
    if args.drone_crash_probe and (not args.drone_physical_collision or args.benchmark_arenas != 1 or args.episodes != 1 or
                                   not (args.shared_q and (args.fixed_simulation_fps is None or args.hybrid_goalonly_pilot) or
                                        fixed_collision_probe or tactical_tabular_probe)):
        parser.error('Crash probe requires one shared-Q episode or a one-arena fixed-60-Hz scripted action budget')
    bounded_tactical_thirty = (args.hybrid_tactical_medium_pilot and
                               (args.shared_q_episode_checkpoints == (10, 30) or args.tactical_hybrid_v1_30_pilot or args.thesis_overnight_300 or args.final_insights_eight) and
                               valid_tactical_medium_fixed_pilot(args))
    if args.drone_physical_collision and args.episodes > 5 and args.shared_q_total_actions is None and not bounded_tactical_thirty and not args.tactical_hybrid_v1_fixed_workload and not args.four_tabular_tactical_pilot and not args.four_tabular_tactical_400_v3 and not args.four_tabular_tactical_400_30_v1 and not args.four_tabular_state_v1_v2 and not args.four_tabular_state_v1_v2_protocol2 and not args.four_tabular_feature_ablation_v1:
        parser.error('Unvalidated physical collision mode is limited to five diagnostic episodes')
    if args.autonomous_hornbeam_probe and (not args.drone_physical_collision or (args.benchmark_arenas != 1 and not (args.tactical_hybrid_v1_qualify or args.tactical_hybrid_v1_sharedq or args.tactical_hybrid_v1_fixed_workload)) or
                                           args.difficulty != 'Medium' or (args.drone_crash_probe and not tactical_tabular_probe) or args.drone_map_probe or
                                           args.drone_attack_probe or (args.fixed_actions is None and not args.tactical_goal_v2)):
        parser.error('Autonomous Hornbeam probe requires one physical Medium arena and a bounded diagnostic')
    if args.drone_local_avoidance_probe and not args.autonomous_hornbeam_probe:
        parser.error('Local avoidance probe requires the autonomous Hornbeam probe')
    if args.autonomous_cover_attack_probe and (not args.autonomous_hornbeam_probe or not args.drone_local_avoidance_probe or
                                               (not args.shared_q and not (args.tactical_tabular_td_v1 or args.tactical_tabular_sarsa_v1 or args.tactical_tabular_double_q_v1 or args.tactical_tabular_episodic_v1) and args.scripted_policy not in
                                                ('TowardGoal', 'TowardCover', 'CoverThenGoal', 'Random'))):
        parser.error('Autonomous cover attack probe requires the Hornbeam/local-avoidance diagnostic')
    if args.autonomous_exposed_route_probe and (not args.autonomous_cover_attack_probe or not args.trace_navigation):
        parser.error('Exposed route probe requires autonomous cover attack and navigation tracing')
    if args.tactical_goal_v2 and not args.autonomous_exposed_route_probe:
        parser.error('Tactical goal v2 requires the exposed Hornbeam route')
    if args.tactical_hybrid_v1_qualify or args.tactical_hybrid_v1_sharedq or args.tactical_hybrid_v1_fixed_workload:
        candidate_path = ROOT / 'Python/DSimBridge/configs/tactical_medium_hybrid_v1.json'
        candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
        candidate_hash = hashlib.sha256(candidate_path.read_bytes()).hexdigest().upper()
        if args.config_sha256 and args.config_sha256.upper() != candidate_hash:
            parser.error('Tactical Hybrid V1 configuration checksum mismatch')
        args.config_sha256 = candidate_hash
        if args.tactical_hybrid_v1_30_pilot and not args.tactical_hybrid_v1_sharedq:
            parser.error('30-episode pilot requires the versioned shared-Q scenario')
        expected_budgets = {1: (30,), 2: (15, 15), 4: (8, 8, 7, 7)}.get(args.benchmark_arenas)
        if (args.benchmark_arenas not in (1, 2, 4) or args.pair_limit != args.benchmark_arenas or
            args.difficulty_pairs != ','.join(map(str, range(args.benchmark_arenas))) or
            (args.tactical_hybrid_v1_30_pilot and
             (args.total_episodes != 30 or tuple(episode_budgets(30, args.benchmark_arenas)) != expected_budgets or
              args.episodes != max(expected_budgets) or args.fixed_clock_mode != 'paced' or
              args.shared_q_evaluation_checkpoint is not None or
              args.shared_q_episode_checkpoints != (max(expected_budgets),))) or
            (args.thesis_overnight_300 and (args.benchmark_arenas != 4 or args.total_episodes != 300 or args.episodes != 75 or
             tuple(episode_budgets(300, 4)) != (75, 75, 75, 75) or args.fixed_clock_mode != 'paced' or
             args.shared_q_episode_checkpoints != (3, 7, 13, 25, 38, 50, 63, 75))) or
            (args.final_insights_eight and (not args.tactical_hybrid_v1_sharedq or args.total_episodes != 8 or
             args.episodes != {1: 8, 2: 4, 4: 2}[args.benchmark_arenas] or args.fixed_clock_mode != 'paced' or
             args.shared_q_episode_checkpoints != (args.episodes,))) or
            (not args.tactical_hybrid_v1_30_pilot and not args.tactical_hybrid_v1_fixed_workload and not args.thesis_overnight_300 and not args.final_insights_eight and
             (args.total_episodes != args.benchmark_arenas * args.episodes or args.episodes not in (1, 2))) or
            (args.tactical_hybrid_v1_qualify and args.episodes != 1) or
            (args.tactical_hybrid_v1_qualify and (args.scripted_policy not in ('TowardGoal', 'TowardCover', 'CoverThenGoal') or args.shared_q)) or
            (args.tactical_hybrid_v1_sharedq and (not args.shared_q or not args.hybrid_tactical_medium_pilot or args.scripted_policy is not None)) or
            (args.tactical_hybrid_v1_fixed_workload and (args.shared_q or args.scripted_policy != 'TowardGoal' or
             args.fixed_actions is None or not 1 <= args.fixed_actions <= 240 or args.total_episodes is not None or
             args.fixed_simulation_fps != 60 or args.episodes != 1000000)) or
            (args.fixed_actions is not None and not args.tactical_hybrid_v1_fixed_workload) or
            not args.drone_physical_collision or not args.tactical_goal_v2 or
            args.attack_dive_version != 2 or not args.stable_cover or not args.all_pairs_rl or
            args.reward_version != 2 or args.observation_version != 2 or args.time_scale != 1 or
            not args.parallel_seed_interleave or
            args.attack_v2_horizon != 1.5 or args.attack_v2_correction != 0.1 or
            args.attack_v2_turn_rate != 180 or args.attack_v2_duration != 3 or args.attack_v2_aim_offset_z != -32 or
            not candidate['routing_enabled'] or candidate['scenario_id'] != 'TacticalMediumHybridV1' or
            hashlib.sha256((ROOT / 'Content/Maps/L_TestMap.umap').read_bytes()).hexdigest().upper() != candidate['map_sha256'] or
            hashlib.sha256((ROOT / 'Python/DSimBridge/configs/tactical_medium_v2.json').read_bytes()).hexdigest().upper() != candidate['source_scenario_sha256'] or
            args.tactical_goal_distance_cm != candidate['route_parameters']['goal_distance_cm'] or
            args.tactical_lateral_offset_cm != candidate['route_parameters']['lateral_offset_cm'] or
            args.tactical_bot_speed != candidate['route_parameters']['bot_speed_cm_s'] or
            len(candidate['pairs']) != 4 or
            any(pair['pair_index'] != i for i, pair in enumerate(candidate['pairs']))):
            parser.error('Tactical Hybrid V1 qualification requires exact scripted one-episode-per-pair physical profile')
    if args.tactical_goal_v2 and not (math.isfinite(args.tactical_goal_distance_cm) and 1200 <= args.tactical_goal_distance_cm <= 5000):
        parser.error('Tactical goal distance must be 1200..5000 cm')
    if args.tactical_bot_speed is not None and (not args.autonomous_cover_attack_probe or not math.isfinite(args.tactical_bot_speed) or
                                                not (-1 <= args.tactical_bot_speed <= 600 or
                                                     args.four_tabular_speed_sweep and args.tactical_bot_speed in (700, 800))):
        parser.error('Tactical bot speed requires autonomous cover attack and -1..600 cm/s')
    if args.tactical_lateral_offset_cm != 0 and (not args.tactical_goal_v2 or not math.isfinite(args.tactical_lateral_offset_cm) or
                                                 abs(args.tactical_lateral_offset_cm) > 1000):
        parser.error('Tactical lateral offset requires goal v2 and at most 1000 cm')
    if args.attack_dive_audit and not args.autonomous_cover_attack_probe:
        parser.error('Attack dive audit requires the autonomous cover attack probe')
    if args.tactical_sight_audit and not args.autonomous_cover_attack_probe:
        parser.error('Tactical sight audit requires the autonomous cover attack probe')
    if args.attack_dive_version == 2 and not (args.drone_physical_collision and args.autonomous_cover_attack_probe):
        parser.error('AttackDive V2 requires physical drone collision and the autonomous attack probe')
    if args.attack_dive_version == 2 and not all((math.isfinite(args.attack_v2_horizon) and 0.05 <= args.attack_v2_horizon <= 3,
        math.isfinite(args.attack_v2_correction) and 1/120 <= args.attack_v2_correction <= 1,
        math.isfinite(args.attack_v2_turn_rate) and 1 <= args.attack_v2_turn_rate <= 720,
        math.isfinite(args.attack_v2_duration) and 0.2 <= args.attack_v2_duration <= 8,
        math.isfinite(args.attack_v2_aim_offset_z) and -100 <= args.attack_v2_aim_offset_z <= 100)):
        parser.error('Invalid AttackDive V2 parameters')
    if args.shared_q_action_audit and not args.shared_q:
        parser.error('Shared-Q action audit requires --shared-q')
    if args.drone_map_probe and (not args.drone_physical_collision or args.drone_crash_probe or
                                 args.benchmark_arenas != 1 or args.episodes != 1 or args.fixed_actions is None):
        parser.error('Map collision probe requires one physical arena and a fixed-action diagnostic budget')
    if args.drone_attack_probe and (not args.drone_physical_collision or args.drone_crash_probe or args.drone_map_probe or
                                    args.benchmark_arenas != 1 or args.episodes != 1 or args.fixed_actions is None):
        parser.error('Attack probe requires one physical arena and a fixed-action diagnostic budget')
    if args.drone_offset_x is not None and (args.difficulty != 'Medium' or not math.isfinite(args.drone_offset_x) or not -5000 <= args.drone_offset_x <= 5000):
        parser.error('Drone offset requires Medium and a finite -5000..5000 cm value')
    if args.intermediate_threat and (args.difficulty != 'Medium' or args.benchmark_arenas != 1 or args.drone_offset_x is not None or args.goal_only or args.fixed_simulation_fps is not None):
        parser.error('Intermediate threat requires one Medium arena, standard clock and no other spawn override')
    tactical_hybrid = args.hybrid_tactical_medium_pilot
    if (args.shared_q_episode_checkpoint_targets is not None or args.shared_q_episode_checkpoints is not None) and not tactical_hybrid:
        parser.error('Episode checkpoint selection requires the guarded tactical fixed-step pilot')
    if args.shared_q_state_version == 2 and (not args.shared_q or
                                              (args.fixed_simulation_fps is not None and not tactical_hybrid)):
        parser.error('Threat-aware shared-Q state requires ordinary shared Q; hybrid clock is not validated')
    goalonly_hybrid = args.hybrid_goalonly_pilot or args.hybrid_goalonly_two_arena_pilot or args.hybrid_goalonly_four_arena_pilot
    hybrid_pilot = goalonly_hybrid or tactical_hybrid
    if sum((args.hybrid_goalonly_pilot, args.hybrid_goalonly_two_arena_pilot,
            args.hybrid_goalonly_four_arena_pilot, tactical_hybrid)) > 1:
        parser.error('Choose one hybrid pilot scope')
    if args.shared_q:
        sync_interval = args.sync_transitions if args.sync_transitions is not None else args.sync_episodes
        if (args.benchmark_arenas not in (1, 2, 4) or
                (args.sync_transitions is None) == (args.sync_episodes is None) or
                (sync_interval or 0) < 1 or args.episodes < 1 or
                not args.seeded_training_rng or not args.all_pairs_rl or
                args.reward_version != 2 or args.observation_version != 2 or not args.stable_cover or
                args.evaluation_table or args.resume_checkpoint or args.scripted_policy or args.fixed_actions is not None or
                (args.shared_q_total_actions is not None and (args.shared_q_evaluation_checkpoint or args.total_episodes is not None or
                    args.shared_q_total_actions < args.benchmark_arenas)) or
                (args.fixed_simulation_fps is not None and not hybrid_pilot) or args.time_scale != 1 or
                sorted(map(int, args.difficulty_pairs.split(','))) != list(range(args.benchmark_arenas)) or
                (args.shared_q_evaluation_checkpoint is not None and not args.shared_q_evaluation_checkpoint.is_file()) or
                (args.shared_q_scripted_control and args.shared_q_evaluation_checkpoint is not None)):
            parser.error('Shared Q requires 1/2/4 validated pairs, one positive interval, v2 reward/observation, seeded RNG, slomo 1 and no fixed clock')
        if not (0 < args.shared_q_alpha <= 1 and 0 <= args.shared_q_gamma <= 1 and 0 <= args.shared_q_epsilon <= 1):
            parser.error('Invalid shared Q hyperparameters')
    elif args.sync_transitions is not None or args.sync_episodes is not None or args.shared_q_evaluation_checkpoint is not None or args.shared_q_total_actions is not None or args.shared_q_episode_checkpoints is not None or args.shared_q_scripted_control or hybrid_pilot:
        parser.error('A synchronization interval requires --shared-q')
    if goalonly_hybrid and not valid_hybrid_pilot(args):
        parser.error('Hybrid pilot requires its exact GoalOnly arena count, fresh shared Q, one-episode barrier, fixed 60 Hz and deterministic timing controls')
    if tactical_hybrid and not valid_tactical_medium_fixed_pilot(args):
        parser.error('Tactical hybrid pilot requires the frozen one-arena Medium V2 profile and a guarded action budget or episode-boundary checkpoint targets')
    if args.max_fps is not None and not 0 <= args.max_fps <= 240:
        parser.error('max-fps must be 0..240')
    if args.fixed_simulation_fps is not None and not 1 <= args.fixed_simulation_fps <= 240:
        parser.error('fixed-simulation-fps must be 1..240')
    if args.fixed_simulation_fps is not None and (args.time_scale != 1 or args.max_fps not in (None, 0) or (args.fixed_actions is None and not (args.fixed_timeout_probe or args.fixed_training_pilot or hybrid_pilot or args.tactical_goal_v2))):
        parser.error('Fixed simulation requires slomo 1, no frame cap, and an action budget or explicit probe')
    if args.fixed_timeout_probe and (args.fixed_simulation_fps is None or args.fixed_actions is not None or not args.goal_only or args.benchmark_arenas != 1 or args.episodes < 1):
        parser.error('Timeout probe requires one GoalOnly fixed-clock arena, episode limit, and no action quota')
    if args.fixed_training_pilot and (args.fixed_simulation_fps is None or args.fixed_actions is not None or args.benchmark_arenas is not None or args.only_pair != 0 or args.pair_limit != 1 or not args.goal_only or not args.seeded_training_rng or not 1 <= args.episodes <= 10):
        parser.error('Fixed training pilot requires one explicit seeded GoalOnly pair and 1..10 episodes')
    if args.fixed_clock_mode == 'paced' and args.fixed_simulation_fps is None:
        parser.error('Paced fixed clock requires --fixed-simulation-fps')
    if args.trace_fixed_steps and (args.fixed_simulation_fps is None or not (args.benchmark_arenas == 1 or args.fixed_training_pilot or args.hybrid_goalonly_two_arena_pilot or args.hybrid_goalonly_four_arena_pilot or args.tactical_hybrid_v1_sharedq or args.tactical_hybrid_v1_fixed_workload)):
        parser.error('Fixed-step trace requires a validated pilot and a fixed simulation clock')
    if args.deterministic_bt_service and args.fixed_simulation_fps is None:
        parser.error('Deterministic BT service requires a fixed simulation clock')
    if args.quantize_fixed_timers and args.fixed_simulation_fps is None:
        parser.error('Quantized timers require a fixed simulation clock')
    if args.quantize_nav_block_detection and args.fixed_simulation_fps is None:
        parser.error('Quantized navigation block detection requires a fixed simulation clock')
    try:
        validate_time_scale(args.time_scale)
        budgets = episode_budgets(args.total_episodes, args.benchmark_arenas) if args.total_episodes is not None else None
    except (ValueError,TypeError) as error:
        parser.error(str(error))
    if args.scripted_policy and (not args.benchmark_arenas or args.save_training):
        parser.error('Scripted benchmarks require benchmark arenas and no Q-table saving')
    if args.fixed_actions is not None and (args.total_episodes is not None or not args.scripted_policy or
            not args.benchmark_arenas or args.fixed_actions < args.benchmark_arenas):
        parser.error('Fixed actions require scripted benchmark arenas and no episode budget')
    if sum((args.tactical_tabular_td_v1, args.tactical_tabular_sarsa_v1, args.tactical_tabular_double_q_v1, args.tactical_tabular_episodic_v1)) > 1:
        parser.error('Select only one tactical tabular algorithm')
    if (args.tactical_tabular_td_v1 or args.tactical_tabular_sarsa_v1 or args.tactical_tabular_double_q_v1 or args.tactical_tabular_episodic_v1) and not (args.benchmark_arenas == args.pair_limit == 1 and
            args.only_pair == 0 and args.algorithm_source == (0 if args.tactical_tabular_episodic_v1 else 3 if args.tactical_tabular_double_q_v1 else 2 if args.tactical_tabular_sarsa_v1 else 1) and not args.all_pairs_rl and
            args.fixed_simulation_fps == 60 and args.fixed_clock_mode == 'paced' and args.time_scale == 1 and
            args.difficulty == 'Medium' and args.difficulty_pairs == '0' and args.reward_version == 2 and
            args.observation_version == 2 and args.stable_cover and args.seeded_training_rng and
            args.tactical_goal_v2 and args.autonomous_exposed_route_probe and args.drone_physical_collision and
            args.attack_dive_version == 2 and args.deterministic_bt_service and args.quantize_fixed_timers and
            args.quantize_nav_block_detection and args.exact_episode_limit and not args.shared_q and
            not args.scripted_policy):
        parser.error('Tactical tabular V1 requires frozen one-pair paced Medium profile and matching source pair')
    if args.benchmark_arenas and not (args.tactical_tabular_td_v1 or args.tactical_tabular_sarsa_v1 or args.tactical_tabular_double_q_v1 or args.tactical_tabular_episodic_v1) and (not args.all_pairs_rl or args.pair_limit != args.benchmark_arenas or args.only_pair is not None):
        parser.error("Benchmark arenas require matching pair-limit, all-pairs-rl, and no only-pair")
    if args.benchmark_arenas and (args.difficulty != 'Medium' or (args.time_scale != 1 and not args.diagnostic_time_scale) or args.reward_version != 2 or not args.stable_cover):
        parser.error("Validated benchmark profile requires Medium, slomo 1, reward v2 and stable-cover")
    if args.resume_checkpoint and (not args.resume_checkpoint.is_file() or not args.checkpoint_identity):
        parser.error("Resume requires an existing full checkpoint and identity")
    if args.checkpoint_identity and (args.only_pair is None or not args.seeded_training_rng or not args.save_training):
        parser.error("Full checkpoints require one explicit pair, seeded RNG and training saves")
    if any(not math.isfinite(v) or v < 0 for v in (args.memory_headroom_gb, args.process_commit_limit_gb)):
        parser.error("Memory limits must be finite and nonnegative")
    if args.disable_performance_monitoring and (args.memory_headroom_gb or args.process_commit_limit_gb):
        parser.error("Memory guard requires performance monitoring")
    if args.evaluation_table and (args.only_pair is None or args.save_training):
        parser.error("Frozen evaluation requires --only-pair and disables Q saving")
    table_hash = hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() if args.evaluation_table else None
    expected_pairs = 1 if args.only_pair is not None else args.pair_limit
    out = ROOT / "Saved" / "Experiments" / f"Run_{args.run_id:03d}"
    if out.exists():
        parser.error(f"Existing run directory: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", f"-DSimPairLimit={args.pair_limit}",
               f"-DSimEpisodeLimit={args.episodes}", f"-DSimRunId={args.run_id}",
               f"-DSimScenarioSeed={args.scenario_seed}",
               f"-DSimGitSHA={subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()}",
               f"-ExecCmds=slomo {args.time_scale}", f"-log=DSim_Cpp_{args.run_id:03d}.log"]
    if args.editor_demo_mode:
        command.extend((f'-DSimEditorDemoMode={args.editor_demo_mode}',
                        f'-DSimEditorDemoClock={args.editor_demo_clock}',
                        f'-DSimEditorDemoArenaCount={args.editor_demo_arena_count}',
                        f'-DSimEditorDemoEpisodesPerArena={args.episodes}',
                        f'-DSimEditorDemoSyncEpisodes={args.editor_demo_sync_episodes}'))
        if args.editor_demo_checkpoint:
            command.append(f'-DSimEditorDemoCheckpoint={args.editor_demo_checkpoint.resolve()}')
    if args.independent_reference_arena_count:
        if args.editor_demo_mode != 'FourIndependent' or args.pair_limit != 4:
            parser.error('Reference arena seed layout requires FourIndependent and four configured pairs')
        command.append(f'-DSimIndependentReferenceArenaCount={args.independent_reference_arena_count}')
    if args.max_fps is not None:
        command = [c.replace(f'-ExecCmds=slomo {args.time_scale}',
                             f'-ExecCmds=slomo {args.time_scale},t.MaxFPS {args.max_fps}') for c in command]
    if args.drone_crash_probe:
        command = [part + ',Automation RunTests DSim.Drone.RuntimeCrashPath'
                   if part.startswith('-ExecCmds=') else part for part in command]
        command.append('-DSimPhysicalCrashProbe')
    if args.drone_map_probe:
        command = [part + ',Automation RunTests DSim.Drone.RuntimeMapCollision'
                   if part.startswith('-ExecCmds=') else part for part in command]
        command.append(f'-DSimMapCollisionProbe={args.drone_map_probe}')
    if args.drone_attack_probe:
        command = [part + ',Automation RunTests DSim.Drone.RuntimeAttackIntegrity'
                   if part.startswith('-ExecCmds=') else part for part in command]
        command.append(f'-DSimAttackProbe={args.drone_attack_probe}')
    if args.fixed_simulation_fps is not None:
        command.append(f'-DSimFixedSimulationFPS={args.fixed_simulation_fps}')
        if args.fixed_clock_mode == 'paced':
            command.append(f'-DSimFixedPacedFPS={args.fixed_simulation_fps}')
        else:
            command.extend(('-UseFixedTimeStep', f'-FPS={args.fixed_simulation_fps}'))
    if args.trace_fixed_steps:
        command.append('-DSimTraceFixedSteps')
    if args.trace_navigation:
        command.append('-DSimTraceNavigation')
    if args.quantize_nav_block_detection:
        command.append('-DSimQuantizeNavBlockDetection')
    if args.fixed_timeout_probe:
        command.append('-DSimFixedTimeoutProbe')
    if args.fixed_training_pilot:
        command.append('-DSimFixedTrainingPilot')
    if args.shared_q:
        command.extend(('-DSimSharedQLearner',
                        f'-DSimSharedQStateVersion={args.shared_q_state_version}',
                        f'-DSimSyncTransitions={args.sync_transitions}' if args.sync_transitions else f'-DSimSyncEpisodes={args.sync_episodes}',
                        f'-DSimSharedQAlpha={args.shared_q_alpha}',
                        f'-DSimSharedQGamma={args.shared_q_gamma}',
                        f'-DSimSharedQEpsilon={args.shared_q_epsilon}'))
        if args.hybrid_goalonly_pilot:
            command.append('-DSimHybridGoalOnlyPilot')
        if args.hybrid_goalonly_two_arena_pilot:
            command.append('-DSimHybridGoalOnlyTwoArenaPilot')
        if args.hybrid_goalonly_four_arena_pilot:
            command.append('-DSimHybridGoalOnlyFourArenaPilot')
        if args.hybrid_tactical_medium_pilot:
            command.append('-DSimHybridTacticalMediumPilot')
        if args.shared_q_scripted_control:
            command.append('-DSimSharedQScriptedTowardGoal')
        if args.shared_q_evaluation_checkpoint:
            command.append(f'-DSimSharedQEvaluationCheckpoint={args.shared_q_evaluation_checkpoint.resolve()}')
        if args.shared_q_total_actions is not None:
            command.append('-DSimSharedQActionBudgets=' + ','.join(map(str, episode_budgets(args.shared_q_total_actions, args.benchmark_arenas))))
        if args.shared_q_episode_checkpoint_targets is not None:
            command.append('-DSimSharedQEpisodeCheckpointTargets=' + ','.join(map(str, args.shared_q_episode_checkpoint_targets)))
        if args.shared_q_episode_checkpoints is not None:
            command.append('-DSimSharedQEpisodeCheckpoints=' + ','.join(map(str, args.shared_q_episode_checkpoints)))
    if args.deterministic_bt_service:
        command.append('-DSimDeterministicBTService')
    if args.quantize_fixed_timers:
        command.append('-DSimQuantizeFixedTimers')
    if args.insights_trace:
        command.extend(('-trace=cpu,frame,bookmark,log',
                        f'-tracefile={out / "profile.utrace"}'))
    if args.evaluation_table:
        command.extend(("-DSimEvaluationOnly", f"-DSimEvaluationTable={args.evaluation_table.resolve()}"))
    elif args.editor_demo_mode != 'FrozenSharedQ':
        command.append("-DSimFreshTraining")
    if args.difficulty:
        command.extend((f"-DSimDifficulty={args.difficulty}",
                        f"-DSimDifficultyPairs={args.difficulty_pairs}"))
    if args.drone_offset_x is not None:
        command.append(f'-DSimDifficultyDroneOffsetX={args.drone_offset_x}')
    if args.intermediate_threat:
        command.append('-DSimIntermediateThreat')
    if args.nav_audit:
        command.append("-DSimDroneNavAudit")
    if args.drone_physical_collision:
        command.append('-DSimDronePhysicalCollision')
    if args.drone_collision_trace:
        command.append('-DSimDroneCollisionTrace')
    if args.autonomous_hornbeam_probe:
        command.append('-DSimAutonomousHornbeamProbe')
    if args.tactical_hybrid_v1_qualify or args.tactical_hybrid_v1_sharedq or args.tactical_hybrid_v1_fixed_workload:
        candidate = json.loads((ROOT / 'Python/DSimBridge/configs/tactical_medium_hybrid_v1.json').read_text(encoding='utf-8'))
        command.extend(('-DSimTacticalHybridMediumV1', '-DSimTacticalHybridCoverNames=' + ','.join(
            pair['candidate_cover_actor'] for pair in candidate['pairs'])))
        if args.tactical_hybrid_v1_30_pilot:
            command.append('-DSimTacticalHybridMedium30Pilot')
        if args.thesis_overnight_300:
            command.append('-DSimThesisOvernight300')
        if args.final_insights_eight:
            command.append('-DSimFinalInsightsEight')
    elif args.thesis_overnight_300:
        command.append('-DSimThesisOvernight300')
    if args.drone_local_avoidance_probe:
        command.append('-DSimDroneLocalAvoidanceProbe')
    if args.autonomous_cover_attack_probe:
        command.append('-DSimAutonomousCoverAttackProbe')
    if args.autonomous_exposed_route_probe:
        command.append('-DSimAutonomousExposedRouteProbe')
        if args.shared_q or args.tactical_tabular_td_v1 or args.tactical_tabular_sarsa_v1 or args.tactical_tabular_double_q_v1 or args.tactical_tabular_episodic_v1 or args.tactical_hybrid_v1_qualify or args.tactical_hybrid_v1_fixed_workload or args.scripted_policy in ('TowardCover', 'Cycle', 'CoverThenGoal', 'Random'):
            command.append('-DSimTacticalCoverPointV2')
    if args.tactical_goal_v2:
        command.extend(('-DSimTacticalGoalV2', '-DSimReachableLocalGoalV2',
                        f'-DSimTacticalGoalDistanceCm={args.tactical_goal_distance_cm}'))
    if args.tactical_bot_speed is not None:
        command.append(f'-DSimTacticalBotSpeedCmS={args.tactical_bot_speed}')
    if args.tactical_lateral_offset_cm:
        command.append(f'-DSimTacticalLateralOffsetCm={args.tactical_lateral_offset_cm}')
    if args.attack_dive_audit:
        command.append('-DSimAttackDiveAudit')
    if args.tactical_sight_audit:
        command.append('-DSimTacticalSightAudit')
    if args.attack_dive_version == 2:
        command.extend(('-DSimAttackDiveV2', f'-DSimAttackV2Horizon={args.attack_v2_horizon}',
                        f'-DSimAttackV2Correction={args.attack_v2_correction}',
                        f'-DSimAttackV2TurnRate={args.attack_v2_turn_rate}',
                        f'-DSimAttackV2Duration={args.attack_v2_duration}',
                        f'-DSimAttackV2AimOffsetZ={args.attack_v2_aim_offset_z}'))
    if args.shared_q_action_audit:
        command.append('-DSimSharedQActionAudit')
    if not args.save_training:
        command.append("-DSimSkipTrainingSave")
    if args.double_q:
        command.append("-DSimPair0DoubleQ")
    if args.algorithm_source is not None:
        command.append(f"-DSimPair0AlgorithmSource={args.algorithm_source}")
    if args.tactical_tabular_td_v1:
        command.append('-DSimTacticalTabularTDV1')
    if args.tactical_tabular_sarsa_v1:
        command.append('-DSimTacticalTabularSarsaV1')
    if args.tactical_tabular_double_q_v1:
        command.append('-DSimTacticalTabularDoubleQV1')
    if args.tactical_tabular_episodic_v1:
        command.append('-DSimTacticalTabularEpisodicV1')
    if tactical_tabular_probe:
        command.append(f'-DSimTacticalStateEncodingVersion={args.tactical_state_encoding_version}')
    if args.tactical_decision_trace:
        command.append('-DSimTacticalDecisionTrace')
    if args.tactical_tabular_timeout_probe:
        command.append('-DSimTacticalTabularTimeoutProbe')
    if args.memory_audit:
        command.append("-DSimMemoryAudit")
    if args.checkpoint_identity:
        command.append(f"-DSimCheckpointIdentity={args.checkpoint_identity}")
    if args.resume_checkpoint:
        command.append(f"-DSimResumeCheckpoint={args.resume_checkpoint.resolve()}")
    if args.suspend_output_log_history:
        command.append("-DSimSuspendOutputLogHistory")
    command.extend((f"-DSimMemoryHeadroomGB={args.memory_headroom_gb}",
                    f"-DSimProcessCommitLimitGB={args.process_commit_limit_gb}"))
    if args.all_pairs_rl:
        command.append("-DSimAllPairsRL")
    if args.benchmark_arenas:
        command.append(f"-DSimBenchmarkArenas={args.benchmark_arenas}")
    if budgets:
        command.append('-DSimEpisodeBudgets=' + ','.join(map(str,budgets)))
    if args.fixed_actions is not None:
        command.append('-DSimFixedActionBudgets=' + ','.join(map(str,episode_budgets(args.fixed_actions,args.benchmark_arenas))))
    if args.scripted_policy:
        command.append(f'-DSimScriptedPolicy={args.scripted_policy}')
    if args.goal_only:
        if args.pair_limit != 1 and not (args.shared_q or (args.scripted_policy and args.fixed_actions is not None)):
            parser.error('Multi-pair GoalOnly requires shared Q or fixed-action scripted control')
        command.append('-DSimGoalOnlyValidation')
    if args.seeded_training_rng:
        command.append("-DSimSeedTrainingRng")
    if args.parallel_seed_interleave:
        command.append("-DSimParallelSeedInterleave")
    if args.disable_performance_monitoring:
        command.append("-DSimDisablePerformanceMonitoring")
    if args.exact_episode_limit:
        command.append("-DSimExactEpisodeLimit")
    if args.only_pair is not None:
        command.append(f"-DSimOnlyPair={args.only_pair}")
    if args.reward_version == 2:
        command.extend(("-DSimRewardSchemaVersion=2", f"-DSimRewardPairs={args.difficulty_pairs}"))
    if args.observation_version == 2:
        command.append('-DSimObservationVersion=2')
    if args.stable_cover:
        command.append(f"-DSimStableCoverPairs={args.difficulty_pairs}")
    tracked = [ROOT / "Content/Maps/L_TestMap.umap",
               ROOT / "Source/DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.cpp",
               ROOT / "Source/DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h",
               ROOT / "Source/DSim/Character/Drone/DSimDronePawn.cpp"]
    if args.benchmark_arenas:
        tracked += [ROOT / p for p in (
            "Source/DSim/AI/Training/DSimSimulationManager.cpp",
            "Source/DSim/AI/Training/DSimSimulationManager.h",
            "Source/DSim/AI/Training/DSimBenchmarkArenas.cpp",
            "Binaries/Win64/UnrealEditor-DSim.dll")]
    source_files=[p for folder in ('Source','Python','Config') for p in (ROOT/folder).rglob('*')
                  if p.is_file() and p.suffix in ('.cpp','.h','.cs','.py','.json','.ini','.txt') and '__pycache__' not in p.parts]
    with zipfile.ZipFile(out/'source_snapshot.zip','x',zipfile.ZIP_DEFLATED) as snapshot:
        for path in source_files:snapshot.write(path,path.relative_to(ROOT).as_posix())
        snapshot.write(ROOT/'DSim.uproject','DSim.uproject')
        snapshot.writestr('working_tree.patch',subprocess.check_output(['git','diff','--binary','HEAD'],cwd=ROOT))
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "git_status": subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip(),
        "sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in tracked},
        "ue_version": "5.8", "build_target": "DSimEditor Win64 Development",
        "run_id": args.run_id, "scenario_seed": args.scenario_seed,
        "difficulty": args.difficulty or "legacy", "time_scale": args.time_scale,
        "episodes": args.episodes,
        "observation_version": args.observation_version,
        "nav_audit": args.nav_audit, "pair_limit": args.pair_limit,
        "save_training": args.save_training, "pair0_double_q": args.double_q,
        "only_pair": args.only_pair,
        "algorithm_source": args.algorithm_source,
        "tactical_tabular_td_v1": args.tactical_tabular_td_v1,
        "tactical_tabular_sarsa_v1": args.tactical_tabular_sarsa_v1,
        "tactical_tabular_double_q_v1": args.tactical_tabular_double_q_v1,
        "tactical_tabular_episodic_v1": args.tactical_tabular_episodic_v1,
        "tactical_state_encoding_version": args.tactical_state_encoding_version if tactical_tabular_probe else None,
        "tactical_decision_trace": args.tactical_decision_trace,
        "four_tabular_state_v1_v2": args.four_tabular_state_v1_v2,
        "four_tabular_state_v1_v2_protocol2": args.four_tabular_state_v1_v2_protocol2,
        "tactical_tabular_timeout_probe": args.tactical_tabular_timeout_probe,
        "four_tabular_speed_sweep": args.four_tabular_speed_sweep,
        "four_tabular_tactical_pilot": args.four_tabular_tactical_pilot,
        "four_tabular_tactical_400_v3": args.four_tabular_tactical_400_v3,
        "four_tabular_tactical_400_30_v1": args.four_tabular_tactical_400_30_v1,
        "memory_audit": args.memory_audit,
        "suspend_output_log_history": args.suspend_output_log_history,
        "memory_headroom_gb": args.memory_headroom_gb,
        "process_commit_limit_gb": args.process_commit_limit_gb,
        "all_pairs_rl": args.all_pairs_rl,
        "benchmark_arenas": args.benchmark_arenas,
        "episode_budgets": budgets,
        "fixed_action_budgets": episode_budgets(args.fixed_actions,args.benchmark_arenas) if args.fixed_actions is not None else None,
        "episode_seed_lists": episode_seeds(args.scenario_seed,budgets) if budgets else None,
        "scripted_policy": args.scripted_policy,
        "goal_only_validation": args.goal_only,
        "time_scale_behavior_validated": False if args.diagnostic_time_scale else None,
        "fps_cap_request": args.max_fps,
        "fixed_simulation_fps": args.fixed_simulation_fps,
        "fixed_clock_mode": args.fixed_clock_mode if args.fixed_simulation_fps is not None else None,
        "trace_fixed_steps": args.trace_fixed_steps,
        "trace_navigation": args.trace_navigation,
        "quantize_nav_block_detection": args.quantize_nav_block_detection,
        "fixed_timeout_probe": args.fixed_timeout_probe,
        "fixed_training_pilot": args.fixed_training_pilot,
        "shared_q": args.shared_q,
        "shared_q_state_version": args.shared_q_state_version if args.shared_q else None,
        "drone_offset_x_cm": args.drone_offset_x,
        "drone_physical_collision": args.drone_physical_collision,
        "drone_collision_trace": args.drone_collision_trace,
        "autonomous_hornbeam_probe": args.autonomous_hornbeam_probe,
        "drone_local_avoidance_probe": args.drone_local_avoidance_probe,
        "autonomous_cover_attack_probe": args.autonomous_cover_attack_probe,
        "tactical_goal_v2": args.tactical_goal_v2,
        "tactical_goal_distance_cm": args.tactical_goal_distance_cm if args.tactical_goal_v2 else None,
        "tactical_bot_speed_cm_s": args.tactical_bot_speed,
        "tactical_lateral_offset_cm": args.tactical_lateral_offset_cm,
        "attack_dive_audit": args.attack_dive_audit,
        "tactical_sight_audit": args.tactical_sight_audit,
        "attack_dive_version": args.attack_dive_version,
        "attack_v2_parameters": {"horizon_seconds": args.attack_v2_horizon,
                                 "correction_seconds": args.attack_v2_correction,
                                 "turn_degrees_per_second": args.attack_v2_turn_rate,
                                 "max_duration_seconds": args.attack_v2_duration,
                                 "aim_offset_z_cm": args.attack_v2_aim_offset_z} if args.attack_dive_version == 2 else None,
        "shared_q_action_audit": args.shared_q_action_audit,
        "drone_crash_probe": args.drone_crash_probe,
        "drone_map_probe": args.drone_map_probe,
        "drone_attack_probe": args.drone_attack_probe,
        "intermediate_threat": args.intermediate_threat,
        "hybrid_goalonly_pilot": args.hybrid_goalonly_pilot,
        "hybrid_goalonly_two_arena_pilot": args.hybrid_goalonly_two_arena_pilot,
        "hybrid_goalonly_four_arena_pilot": args.hybrid_goalonly_four_arena_pilot,
        "hybrid_tactical_medium_pilot": args.hybrid_tactical_medium_pilot,
        "tactical_hybrid_v1_fixed_workload": args.tactical_hybrid_v1_fixed_workload,
        "final_insights_eight": args.final_insights_eight,
        "shared_q_scripted_control": args.shared_q_scripted_control,
        "synchronization_interval": {"transitions_per_arena": args.sync_transitions, "episodes_per_arena": args.sync_episodes},
        "shared_q_hyperparameters": {"alpha": args.shared_q_alpha, "gamma": args.shared_q_gamma, "epsilon": args.shared_q_epsilon} if args.shared_q else None,
        "shared_q_evaluation_checkpoint": str(args.shared_q_evaluation_checkpoint.resolve()) if args.shared_q_evaluation_checkpoint else None,
        "shared_q_evaluation_checkpoint_sha256": hashlib.sha256(args.shared_q_evaluation_checkpoint.read_bytes()).hexdigest() if args.shared_q_evaluation_checkpoint else None,
        "shared_q_action_budgets": episode_budgets(args.shared_q_total_actions, args.benchmark_arenas) if args.shared_q_total_actions is not None else None,
        "shared_q_episode_checkpoint_targets": args.shared_q_episode_checkpoint_targets,
        "shared_q_episode_checkpoints": args.shared_q_episode_checkpoints,
        "deterministic_bt_service": args.deterministic_bt_service,
        "quantize_fixed_timers": args.quantize_fixed_timers,
        "insights_trace": args.insights_trace,
        "hardware": hardware_metadata(),
        "source_snapshot_sha256": hashlib.sha256((out/'source_snapshot.zip').read_bytes()).hexdigest(),
        "runtime_source_sha256": {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
        "seeded_training_rng": args.seeded_training_rng,
        "parallel_seed_interleave": args.parallel_seed_interleave,
        "performance_monitoring": not args.disable_performance_monitoring,
        "exact_episode_limit": args.exact_episode_limit,
        "reward_schema_version": args.reward_version,
        "stable_cover": args.stable_cover,
        "config_sha256": args.config_sha256,
        "checkpoint_identity": args.checkpoint_identity,
        "resume_checkpoint": str(args.resume_checkpoint.resolve()) if args.resume_checkpoint else None,
        "resume_checkpoint_sha256": hashlib.sha256(args.resume_checkpoint.read_bytes()).hexdigest() if args.resume_checkpoint else None,
        "evaluation_table": str(args.evaluation_table.resolve()) if args.evaluation_table else None,
        "evaluation_table_sha256_before": table_hash,
        "command": command, "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }, indent=2), encoding="utf-8")
    started = time.monotonic()
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    finished = 0
    try:
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            if args.fixed_actions is not None or args.shared_q_total_actions is not None:
                summary_path = out / 'run_summary.json'
                if summary_path.exists():
                    summary = json.loads(summary_path.read_text())
                    exact_actions = args.fixed_actions if args.fixed_actions is not None else args.shared_q_total_actions
                    if not summary.get('Complete') or summary.get('ExecutedActions') != exact_actions or (args.fixed_actions is not None and not summary.get('FixedActionBudgetMode')):
                        raise RuntimeError(f"Fixed action run incomplete or mismatched: {summary}")
                    break
                if process.poll() is not None:
                    raise RuntimeError(f"Unreal exited before fixed action budget: {process.returncode}")
                time.sleep(0.25)
                continue
            summaries = list(out.rglob("episode_summary.csv"))
            finished = 0
            for path in summaries:
                with path.open(encoding="utf-8") as file:
                    rows=list(csv.DictReader(file))
                    pair=int(rows[0]['PairIndex']) if rows else -1
                    target=budgets[pair] if budgets and 0 <= pair < len(budgets) else args.episodes
                    finished += len(rows) >= target
            if finished >= expected_pairs:
                summary_path = out / 'run_summary.json'
                if summary_path.exists():
                    summary = json.loads(summary_path.read_text())
                    if not summary.get('Complete'):
                        raise RuntimeError(f"Incomplete run: {summary.get('Status')}")
                    break
            if process.poll() is not None:
                raise RuntimeError(f"Unreal exited early: {process.returncode}")
            summary_path = out / 'run_summary.json'
            if summary_path.exists():
                summary = json.loads(summary_path.read_text())
                if summary.get('ActiveArenaCount') != expected_pairs:
                    raise RuntimeError(f"Completed run has {summary.get('ActiveArenaCount')} arenas, expected {expected_pairs}")
            time.sleep(1)
        else:
            raise TimeoutError(f"C++ smoke produced {finished}/{expected_pairs} pair summaries")
        if args.drone_crash_probe or args.drone_map_probe or args.drone_attack_probe:
            expected_test = ('RuntimeCrashPath' if args.drone_crash_probe else
                             'RuntimeMapCollision' if args.drone_map_probe else 'RuntimeAttackIntegrity')
            automation_log = ROOT / 'Saved' / 'Logs' / f'DSim_Cpp_{args.run_id:03d}.log'
            log_text = automation_log.read_text(encoding='utf-8', errors='replace') if automation_log.exists() else ''
            if f'Test Completed. Result={{Success}} Name={{{expected_test}}}' not in log_text or \
                    f'Test Completed. Result={{Fail}} Name={{{expected_test}}}' in log_text:
                raise RuntimeError(f'Physical drone automation did not pass: {expected_test}; inspect {automation_log}')
    except Exception as error:
        log_path = ROOT / "Saved/Logs" / f"DSim_Cpp_{args.run_id:03d}.log"
        tail = ""
        if log_path.exists():
            with log_path.open('rb') as file:
                file.seek(max(0, log_path.stat().st_size - 262144))
                tail = file.read().decode('utf-8', errors='replace')
        status = 'FAILED_OOM' if 'Ran out of memory' in tail else 'FAILED'
        summary_path = out / 'run_summary.json'
        if summary_path.exists():
            status = json.loads(summary_path.read_text()).get('Status', status)
        (out / 'failure_status.json').write_text(json.dumps({
            'status': status, 'complete': False, 'error': repr(error),
            'wall_seconds': time.monotonic() - started}, indent=2), encoding='utf-8')
        raise
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    log = ROOT / "Saved" / "Logs" / f"DSim_Cpp_{args.run_id:03d}.log"
    if args.tactical_hybrid_v1_qualify or args.tactical_hybrid_v1_sharedq or args.tactical_hybrid_v1_fixed_workload:
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
        validate_tactical_hybrid_geometry(lines, candidate, args.benchmark_arenas, args.episodes, budgets,
                                          fixed_workload=args.tactical_hybrid_v1_fixed_workload)
    wall_seconds = time.monotonic() - started
    all_rows = []
    for path in out.rglob("episode_summary.csv"):
        with path.open(encoding="utf-8") as file:
            all_rows.extend(csv.DictReader(file))
    actions = sum(sum(int(row[key]) for key in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount")) for row in all_rows)
    if args.fixed_actions is not None or args.shared_q_total_actions is not None:
        summary=json.loads((out/'run_summary.json').read_text())
        exact_actions = args.fixed_actions if args.fixed_actions is not None else args.shared_q_total_actions
        if actions != exact_actions or summary['ExecutedActions'] != exact_actions or not summary['Complete']:
            raise RuntimeError('Fixed workload action counters do not reconcile')
        if args.fixed_simulation_fps is not None and args.fixed_actions is not None:
            validate_fixed_clock_summary(summary, args.fixed_actions, args.fixed_simulation_fps)
    (out / "run_metrics.json").write_text(json.dumps({"wall_seconds": wall_seconds,
        "episodes": len(all_rows), "executed_actions": actions,
        "actions_per_second": actions / wall_seconds, "episodes_per_second": len(all_rows) / wall_seconds,
        "evaluation_table_sha256_after": hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() if args.evaluation_table else None}, indent=2), encoding="utf-8")
    if args.evaluation_table and hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() != table_hash:
        raise RuntimeError("Evaluation modified the input Q table")
    if args.shared_q_episode_checkpoint_targets is not None:
        from shared_q_budget_checkpoints import write_boundary_index
        write_boundary_index(out, args.shared_q_episode_checkpoint_targets)
    if args.shared_q_episode_checkpoints is not None and not args.tactical_hybrid_v1_sharedq:
        from shared_q_budget_checkpoints import write_episode_index
        write_episode_index(out, args.shared_q_episode_checkpoints)
    if args.difficulty:
        with log.open(encoding="utf-8", errors="replace") as file:
            actual = [line.strip() for line in file if "[ScenarioDifficulty] run=" in line]
        targets = {int(value) for value in args.difficulty_pairs.split(",")}
        if {int(line.split("pair=")[1].split()[0]) for line in actual} != targets:
            raise RuntimeError(f"Difficulty applied to unexpected pairs: {actual}")
    print(f"C++ smoke completed: {len(all_rows)} episode rows across {expected_pairs} pairs; profile pairs verified", flush=True)


if __name__ == "__main__":
    main()
