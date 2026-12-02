# Run vkd3d-proton's submission and fence threads on performance cores

Apply `vkd3d-latency-critical-threads.patch` to vkd3d-proton commit `bfdb811c6d7ccd8c6151f19532654b063a6631f2`. It applies with zero fuzz on its own, after the other carried vkd3d-proton patches and `vkd3d-fence-worker-skip-observed-wait.patch`, and also to `71cae091b06571e51446cf2a937f0b04c237c04d`, the revision in the GPUBench D3D12 kit. It changes native Linux builds (`libvkd3d-proton-d3d12core.so`). In Windows builds, including the ARM64X DLLs under Proton, the new function compiles to nothing.

## Problem

Every D3D12 `ExecuteCommandLists` passes through vkd3d-proton's queue submission thread (`vkd3d_queue`), and every completion that a CPU wait depends on passes through its fence worker (`vkd3d_fence`). Each wakes, works for a few microseconds and sleeps again. The threads look nearly idle to the scheduler, so on a CPU with cores of different capacity they run on an efficiency core at a low clock.

On J700 (two performance cores of capacity 1024, four efficiency cores of capacity 426), GPUBench `compute.light` at depth 1 takes 174 µs per submit through D3D12. Native Vulkan on the same machine and driver takes 102 µs. A scheduler trace of the D3D12 run put `vkd3d_queue` on an efficiency core in 2,132 of 2,167 cycles, mostly at 1.46 GHz. There, the thread took about 38 µs from waking to the return of the submit ioctl. Pinned to the performance cores, the same step took 14 µs and the run took 131 µs per submit.

## Change

When each of the two threads starts, it asks for the full utilization clamp: `sched_setattr()` with `SCHED_FLAG_UTIL_CLAMP_MIN` and `sched_util_min` set to the top of the clamp range (1024, `SCHED_CAPACITY_SCALE`). It keeps its scheduling policy, nice value and CPU affinity (`SCHED_FLAG_KEEP_POLICY | SCHED_FLAG_KEEP_PARAMS`).

The scheduler treats a clamped task as not fitting a lower-capacity CPU, so it wakes the thread on a performance core when one is available. `schedutil` raises that core's clock while the thread is runnable, and the clamp stops counting once the thread sleeps. The request needs no privilege. Where the kernel has no utilization clamping, or seccomp or SELinux refuses the call, nothing changes and vkd3d-proton logs one info line: `Could not mark internal threads latency-critical, errno N.` There is no setting or environment variable.

Only these two threads are marked. Application threads, the shared-fence worker and vkd3d-proton's other helper threads keep the default placement.

The Aurora kernel configuration has `CONFIG_UCLAMP_TASK=y` and `CONFIG_UCLAMP_TASK_GROUP=y`. `kernel.sched_util_clamp_min` (default 1024) and a cgroup's `cpu.uclamp.max` still cap the effective clamp.
