"""
Franka Open Drawer policyを起動。
10秒で自動停止する（クラッシュ回避のため短時間で完結させる）。
もう一度動かしたい時は Play ボタンを押し直す。
"""
import asyncio
import numpy as np
import omni
import omni.timeline
from isaacsim.core.prims import SingleArticulation
from isaacsim.core.api import World
from isaacsim.robot.policy.examples.robots.franka import FrankaOpenDrawerPolicy

# 自動停止までの秒数
AUTO_STOP_SECONDS = 10.0

async def setup():
    if World.instance() is not None:
        World.instance().clear_instance()

    world = World(
        stage_units_in_meters=1.0,
        physics_dt=1.0 / 400.0,
        rendering_dt=1.0 / 60.0,
    )

    await world.initialize_simulation_context_async()

    cabinet = SingleArticulation(prim_path="/World/cabinet", name="cabinet")
    franka = FrankaOpenDrawerPolicy(
        prim_path="/World/franka",
        name="franka",
        cabinet=cabinet,
    )

    state = {
        "physics_ready": False,
        "franka": franka,
        "world": world,
        "stopped": False,
    }

    def on_physics_step(step_size):
        f = state["franka"]
        w = state["world"]

        if w.current_time >= AUTO_STOP_SECONDS and not state["stopped"]:
            state["stopped"] = True
            state["physics_ready"] = False
            omni.timeline.get_timeline_interface().stop()
            print(f"[{AUTO_STOP_SECONDS}秒経過] 自動停止しました。もう一度Playを押すと再実行できます。")
            return

        if state["physics_ready"]:
            f.forward(step_size)
        else:
            state["physics_ready"] = True
            state["stopped"] = False
            f.initialize()
            f.post_reset()
            f.robot.set_joints_default_state(f.default_pos)

    def on_play(event):
        state["physics_ready"] = False
        state["stopped"] = False
        if not world.physics_callback_exists("franka_policy_step"):
            world.add_physics_callback("franka_policy_step", on_physics_step)

    timeline = omni.timeline.get_timeline_interface()
    sub = timeline.get_timeline_event_stream().create_subscription_to_pop_by_type(
        int(omni.timeline.TimelineEventType.PLAY), on_play
    )

    import sys
    sys.modules['__main__']._franka_policy_state = state
    sys.modules['__main__']._franka_policy_sub = sub

    print(f"Setup complete. Press Play to start. (Auto-stop after {AUTO_STOP_SECONDS}s)")

asyncio.ensure_future(setup())
print("Setup task created. Wait a moment then press Play.")
