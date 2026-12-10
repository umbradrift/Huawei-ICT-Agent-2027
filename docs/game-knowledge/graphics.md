# PC 游戏图形设置手册

面向游戏性能诊断。先读「诊断与决策」，再按游戏菜单和报告读取对应章节。这里覆盖常见设置及其底层机制，具体游戏的命名、档位、联动和性能收益以对应版本与机器的实测为准。引擎文档描述实现可能性，同名选项如何映射到某款游戏，需要独立证据。

## decision 诊断与决策

先确定目标是降低卡顿、提高实际渲染帧率、优化输入响应，还是在稳定达标后提升画质。向玩家取得游戏版本、当前设置截图或明确文本、插帧状态、场景、输出分辨率、刷新率及希望保留的画质。游戏手册提供菜单映射，当前菜单用于核对选项和档位。缺少映射时询问或标成有条件的建议。

| 已观察到的现象 | 优先试验 | 适合补采的数据 |
| --- | --- | --- |
| 超预算帧里 GPU 活跃时间较高 | 固定插帧、限帧和场景，降低一级内部渲染比例或用较高画质的超分作对照。若问题集中在水面、雨雾、夜景附近，考虑依次测试反射、体积效果和动态阴影。 | GPU 帧时间、显存预算、渲染/显示帧时间。 |
| 内部分辨率降低后仍相近，且怀疑 CPU 或提交瓶颈 | 分辨率还原，核对限帧、同步、混合显卡以及后台竞争。若存在对应选项，单试视距、物体或人群密度。 | 每核 CPU、游戏线程或渲染线程时间、WPR 调度轨迹。整机 CPU 数据只提供背景。 |
| 已有显存预算紧张、纹理反复变糊、资源逐出等证据 | 优先降低纹理一级，核对高清材质包、RT 与输出缓冲。 | 当前使用量与适用预算、资源驻留、负载时段。系统 RAM 低不能直接判定显存不足。 |
| 仅第一次到某区域或首次看见特效时出现长帧 | 固定路线重复，先比较冷启动和预热。若证据指向加载，试降低消耗流送预算的视距或纹理。 | 文件 I/O、硬缺页、资源流送及 PSO/Shader 事件。单凭磁盘峰值无法归因。 |
| 应用提交平稳，玩家仍感觉顿挫 | 检查显示刷新、同步、限帧、插帧及呈现模式。联机独有的橡皮筋另查网络。 | 显示帧间隔、掉帧、输入延迟、刷新率与网络指标。 |
| 在重负载代表场景也有持续余量 | 按偏好提高一项。远景闪烁优先抗锯齿，贴图模糊且显存有余量优先纹理，电影画面可试照明或更高内部比例。 | P95/P99、长帧频率、画面变化、显存余量。单次达标不足以确认余量。 |

计划只包含一个可复测改动。写明菜单、当前值、建议值、理由、画面或延迟代价、复测方法及恢复值。首版建议由玩家在游戏菜单调整。比较时固定视角路线、模式、分辨率、帧限制、插帧（除非它正是变量）、供电及可比的预热状态。报告的 P99 和长帧率反映此次应用呈现采样。显示插帧与输入延迟使用额外的数据。因降画质产生色带、闪烁、拖影或竞技可见性损失时，以玩家的取舍为准。临时性波动用重复测量处理。来源：[PresentMon 指标](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md)、[Unreal 渲染优化](https://dev.epicgames.com/documentation/unreal-engine/guidelines-for-optimizing-rendering-for-realtime-in-unreal-engine)、[Windows 显存预算](https://learn.microsoft.com/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info)。

## resolution 分辨率、抗锯齿与超分

| 设置（常见别名） | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| 输出分辨率 Resolution | 给显示输出分配像素，可能同时影响 UI、合成和后处理。 | 降低会减少部分像素成本，但可能让文字或全屏输出模糊。通常先试独立的内部比例。 |
| 渲染比例 Render Scale、Screen Percentage | 游戏先以另一尺寸渲染 3D 再缩放。80% 线性比例对应约 64% 的内部像素。 | 减少像素着色和部分缓冲开销，收益不等于像素减少比例。几何、CPU 或输出分辨率级后处理仍有成本。 |
| 动态分辨率 DRS | 按预算自动调整内部比例。 | 适合 GPU 负载起伏，观察清晰度波动及实际幅度。固定比例更适合定位瓶颈。 |
| 超采样 SSAA、超分辨率渲染、DSR/VSR | 用更高分辨率渲染再下采样。 | 更清楚、更少闪烁，像素时间和缓冲开销通常上升。 |
| FXAA / SMAA | 对当前帧寻找边缘并平滑，部分 SMAA 实现会叠加其他采样。 | 普通单帧变体通常成本较低，对细栅栏和动态闪烁的效果由实现决定。 |
| MSAA 2×/4×/8× | 对几何边缘增加覆盖采样，某些渲染路径会额外着色并解析缓冲。 | 带宽、显存和解析成本随实现和采样增加。适合支持它的游戏，不能直接解决材质高光闪烁。 |
| TAA、原生 AA、DLAA、XeSS Native AA | 用历史样本重建边缘或在接近原生输入下消除锯齿。 | 改善动态稳定性，可能有拖影与泛糊。原生模式通常保留高输入像素开销。 |
| DLSS SR、FSR 时域超分、XeSS SR、TSR | 较低输入渲染，使用运动矢量、深度、历史等补足细节，具体训练模型和输入视实现而定。 | 降低 GPU 像素负载，重建自身也耗时。Quality 到 Performance 通常减少输入像素并牺牲细节。 |
| FSR 1、NIS、空间超分 | 从单帧放大并可加锐化。 | 可减少渲染像素成本，细节稳定和透明物体表现按实测决定。游戏内与驱动级做法可能不同。 |
| 锐化 CAS、Sharpening | 通过局部对比增强边缘。 | 多数是画面取舍，太高会带来光晕或噪点。无法代替真正增加采样细节。 |

来源：[Unreal TSR](https://dev.epicgames.com/documentation/unreal-engine/temporal-super-resolution-in-unreal-engine)、[动态分辨率](https://dev.epicgames.com/documentation/unreal-engine/dynamic-resolution-in-unreal-engine)、[NVIDIA DLSS](https://developer.nvidia.com/rtx/dlss)、[AMD FSR](https://gpuopen.com/amd-fsr-upscaling/)、[AMD FSR 1](https://gpuopen.com/fidelityfx-superresolution/)、[Intel XeSS](https://github.com/intel/xess)、[Unity URP 设置](https://docs.unity.com/en-us/engine/6000.5/manual/render-pipelines/universal-render-pipeline/urp-reference/universalrp-asset)。

## presentation 插帧、显示与输入延迟

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| DLSS FG / Multi Frame Generation、FSR FG、XeSS FG | 利用运动信息与帧图像合成中间帧。引擎集成常有深度、运动矢量或 HUD 处理。 | 提高输出更新频率，基础渲染帧率、模拟更新和实际响应须分别量测。有合成成本，快速运动与 HUD 查重影、伪影和延迟。 |
| 驱动级插帧（如 AMD AFMF） | 驱动在自己的呈现链路上插帧，能利用的数据及支持条件随方案。 | 对单款游戏比较基础帧、输出帧、帧节奏和输入延迟。核对是否与游戏内插帧叠加。 |
| Reflex、Anti-Lag 2、XeLL | 在支持的游戏里调节 CPU/GPU 提交时序，减少部分排队。 | 适合延迟目标，对平均 FPS 的影响需实测。驱动低延迟模式与游戏内 SDK 分开看，Boost 还需看功耗及热限制。 |
| 帧率上限 Frame Cap | 限制生成或提交节奏，游戏内、驱动、外部限制器可能作用于不同阶段。 | 过低会限制流畅度，合理上限可能减少热负载和波动。设定试验目标后核对同步和插帧的实际约束。 |
| VSync、三重缓冲 | 与显示扫描周期协同，缓冲机制可能改变等待或排队。 | 对画面撕裂、等待和延迟有取舍。实际行为与 API、交换链、队列有关。 |
| VRR、G-SYNC、FreeSync | 支持条件下显示器在一定范围内随帧变化刷新。 | 改善同步体验。超出有效范围时核对限帧、同步或低帧率补偿，硬件渲染成本无直接变化。 |
| 独占全屏、无边框、窗口 | 影响交换链、合成、覆盖层与显示路径。 | 现代 flip 模型可让无边框体验接近独占，实际验证切屏、叠层、HDR、VRR 与延迟。 |
| 刷新率、HDR、Auto HDR、色调映射 | 刷新率约束显示扫描频率。HDR 设置影响显示输出与颜色转换。 | 核对 Windows 实际刷新率、屏幕和链路。HDR 按视觉偏好及兼容性测，不把开关当成固定提帧项。 |

来源：[AMD AFMF](https://www.amd.com/en/products/software/adrenalin/afmf.html)、[NVIDIA Reflex](https://developer.nvidia.com/performance-rendering-tools/reflex)、[AMD 帧生成](https://gpuopen.com/amd-fsr-framegeneration/)、[Intel XeSS-FG](https://www.intel.com/content/www/us/en/developer/articles/technical/xess-fg-developer-guide.html)、[Windows flip model](https://learn.microsoft.com/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model)、[Windows VRR](https://learn.microsoft.com/windows/win32/direct3ddxgi/variable-refresh-rate-displays)、[Windows 窗口游戏优化](https://support.microsoft.com/en-us/windows/hardware/display-graphics/optimizations-for-windowed-games-in-windows-11)。

## textures 纹理、材质与显存

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| Texture Quality、高清材质包 | 提高表面图像及可驻留的高分辨率 mip，部分游戏包含额外材质。 | 主要影响显存与流送。显存够时调低收益可能小，预算不足时可能减少逐出、贴图模糊及长帧。 |
| Streaming Budget、纹理池 | 决定纹理流送可管理的驻留预算，控制精细 mip 保留。 | 过低频繁降级或重载，过高挤压其他缓冲。要看进程实际预算与多个资源争用。 |
| Anisotropic Filtering、AF 2×–16× | 斜角地面等表面使用方向相关的采样过滤。 | 改善斜视清晰度，带来采样和带宽成本，独立于材质分辨率。 |
| Bilinear、Trilinear、Mip Bias | 跨纹素插值、跨 mip 级混合、偏移所取纹理层级。 | 负偏移可能提高细节，同时增加闪烁与带宽压力。先观察动态画面。 |
| Material / Shader Quality、POM | 改变材质分支、采样复杂度、视差与表面细节。 | 可能主要是像素 GPU 负担，材质菜单有时同时改多项。启用前核对游戏说明。 |
| Terrain Texture / Detail、Virtual Textures | 地形混合多层纹理，虚拟纹理按页驻留。 | 高质量可能增加纹理读取、流送或渲染成本。仅在相同视角比较贴图和帧时间。 |

来源：[Epic 纹理流送](https://dev.epicgames.com/documentation/unreal-engine/texture-streaming-in-unreal-engine)、[纹理池指标](https://dev.epicgames.com/documentation/unreal-engine/texture-streaming-metrics-in-unreal-engine)、[Microsoft 显存预算](https://learn.microsoft.com/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info)、[Unity QualitySettings](https://docs.unity3d.com/cn/current/ScriptReference/QualitySettings.html)。

## geometry 视距、几何、人群与植被

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| View Distance、Draw Distance | 决定多远的对象进入可见与渲染范围，可能联动流送。 | 增加绘制调用、CPU 裁剪、GPU 几何和阴影处理。竞技需验证远处角色能否正常识别。 |
| Model Detail / LOD / Geometry Quality | 远处模型切低多边形或替代网格，有些游戏以屏幕大小选择。 | 降低可减少几何和部分提交负担，可能引起物体跳变。 |
| Terrain Quality、Tessellation、Displacement | 细分网格、提高高度细节或改变地形网格级别。 | GPU 几何成本、额外采样与阴影成本按场景而变。 |
| Nanite、虚拟几何 | 按屏幕贡献选择网格簇与几何级别，按需流送。 | 关注实例数、重叠遮挡、WPO 植被、阴影与数据驻留。不同游戏的开关可能切换整个渲染路径。 |
| Foliage、Grass Density | 影响草木实例、动画、透明裁剪和投影。 | CPU/GPU 均可能受益，林地与草地相同路线复测。 |
| Crowd、Traffic、Population | 更多实体、动画、可能涉及 AI 与物理和渲染提交。 | 城市或多人聚集场景优先看 CPU 与 GPU 证据。联机服务器允许的范围依游戏决定。 |
| 动画、布料、破坏与物理质量 | 增加骨骼更新、模拟子步、碰撞体或 GPU 模拟。 | 性能资源取决于实现。判断后台 CPU 竞争或特定爆炸场景时再测。 |
| Decals、弹痕、尸体数量 | 用附加绘制/合成或保留实体状态提供细节。 | 内容密集时累积带宽、过绘与对象负载。前后对照需保留相似战斗状态。 |

来源：[Unreal Scalability](https://dev.epicgames.com/documentation/unreal-engine/scalability-reference-for-unreal-engine)、[Unreal 渲染优化](https://dev.epicgames.com/documentation/unreal-engine/guidelines-for-optimizing-rendering-for-realtime-in-unreal-engine)、[Nanite 地形](https://dev.epicgames.com/documentation/unreal-engine/using-nanite-with-landscapes-in-unreal-engine)、[Unity URP 优化](https://docs.unity.com/en-us/engine/6000.0/manual/analysis/graphics-performance-profiling/in-urp/optimize-for-better-performance)。

## shadows 灯光、阴影与环境遮蔽

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| Shadow Maps、分辨率 / Atlas | 从光源渲染深度图供采样。 | 高分辨率增加显存与深度渲染成本，降低后会变模糊或出现锯齿。 |
| Shadow Distance、Cascade Count | 阴影覆盖更远并按视锥范围划分分段。 | 远物更多、可能重复绘制，常可在保持近处阴影的前提下降档。 |
| VSM、虚拟阴影贴图 | 按页分配高分辨率阴影，缓存有效页。 | 动态物体、移动光源、植被可能导致页失效频繁重绘。可看移动镜头和阴影相关异常。 |
| Contact Shadows、Soft Shadows、PCF / PCSS | 用屏幕深度追踪小尺度阴影或多次过滤深度以模拟柔化。 | 随屏幕空间采样或过滤开销变化。关闭后观察人物脚底和近处接触区域。 |
| 动态光源、Lighting Quality | 控制活跃灯光数、影响范围与是否投影，可能切换渲染路径。 | 多光源夜景易出现像素着色、阴影和提交负担。 |
| SSAO、HBAO、GTAO、CACAO | 用深度、法线和邻域采样估计遮蔽，加深角落及接触处。 | 大多是 GPU 屏幕空间成本与带宽，降低后立体层次可能变弱。RTAO 查光追章节。 |

来源：[Epic Scalability](https://dev.epicgames.com/documentation/unreal-engine/scalability-reference-for-unreal-engine)、[Virtual Shadow Maps](https://dev.epicgames.com/documentation/unreal-engine/virtual-shadow-maps-in-unreal-engine)、[Unity URP Shadows](https://docs.unity.com/en-us/engine/6000.3/manual/lighting-overview/lighting/shadows-in-urp/shadows-optimization)、[AMD CACAO](https://gpuopen.com/fidelityfx-cacao/)。

## lighting 全局光照、反射、光追与路径追踪

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| Static Lighting、Lightmaps、Probes | 预烘焙光照或离散探针提供照明。 | 节省部分实时计算，依然消耗纹理和内存，静态方案的画面响应取决于游戏。 |
| SSGI、屏幕空间 GI | 用当前深度和颜色近似间接光，往往结合时域积累。 | 受画面可见范围限制，成本随像素与采样变化，边缘和遮挡区可能不稳定。 |
| Lumen GI / Reflections | 结合屏幕追踪、场景表示与缓存。软件和硬件光追路径实现不同。 | GPU 成本取决于缓存、光线与场景更新。GI 与反射可分别试，观察室内明暗与镜面。 |
| SSR、屏幕空间反射 | 根据屏幕深度沿反射光线搜索屏幕上已有画面。 | 有像素和带宽成本，屏幕外物体无法由 SSR 本身覆盖，低档可能更噪或更少反射。 |
| Cubemap、Reflection Probe、Planar Reflection | 环境贴图或探针近似反射。平面反射可从镜像视角额外绘制。 | 动态更新探针和真正的平面反射可能较贵，尤其大面积水镜场景。 |
| RT Shadows、RT Reflections、RTGI、RTAO | 追踪光线和几何相交，通常伴随加速结构更新与降噪。 | 可提高 GPU 与显存压力。先找最影响目标场景的单项，勿套用所有游戏的统一收益。 |
| Path Tracing / Full Ray Tracing | 视实现用多次采样和反弹模拟更多光传输，经重建或降噪得到结果。 | 通常明显改变整条渲染预算。高档应验证基础渲染帧率和图像稳定性。 |
| Ray Reconstruction、Denoiser、RT Samples / Bounces | 重建或降噪解决低采样噪声，采样数与反弹控制追踪预算。 | 降采样可能更噪，重建质量、拖影及性能取决于游戏接法和所选模式。 |

来源：[Epic Path Tracer](https://dev.epicgames.com/documentation/en-us/unreal-engine/path-tracer-in-unreal-engine)、[Epic Lumen](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-technical-details-in-unreal-engine)、[Unreal 后处理](https://dev.epicgames.com/documentation/unreal-engine/post-process-effects-in-unreal-engine)、[NVIDIA DLSS 与 Ray Reconstruction](https://developer.nvidia.com/rtx/dlss)、[AMD FidelityFX SDK](https://gpuopen.com/manuals/fidelityfx_sdk/)。

## effects 体积、水面、特效和后处理

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| Volumetric Fog / Lighting、God Rays | 在体积网格或屏幕空间近似光散射。 | 分辨率、步数、受光数量、投影可影响 GPU 负载。部分游戏把体积质量绑到阴影。 |
| Volumetric Clouds、Cloud Quality | 逐步采样 3D 密度和光照，常带历史重建。 | 看天空广阔的场景，高档可能加步数、分辨率或阴影。 |
| Water Quality、Ocean Simulation | 波面可用几何、频谱或纹理模拟，并结合折射、反射和泡沫。 | 水面占屏高时测着色、反射与额外绘制，差异依游戏。 |
| Particles、VFX、Transparency | 烟尘、火花等模拟和透明分层，可能产生多次像素覆盖。 | 粒子多或贴近镜头时 GPU 成本容易上升，CPU/GPU 模拟看引擎。竞技应确认关键视觉信息仍清楚。 |
| Hair、Fur、Strand Rendering | 用发丝几何或卡片计算覆盖、光照、阴影及可选模拟。 | 同画面角色数量和镜头距离变化时负载不同。 |
| Motion Blur、Depth of Field | 用运动矢量或深度分布做重采样和模糊。 | 广泛影响清晰感，高质量景深可能有可见 GPU 代价。运动模糊可按偏好关。 |
| Bloom、Lens Flares、Light Shafts | 提取光亮、高斯/多层模糊或额外光学合成。 | 常依渲染分辨率和实现，先检查设置是否成组。 |
| Film Grain、Chromatic Aberration、Vignette、Color Grading | 色彩映射、边缘、噪点等像素合成。 | 许多实现合并在后处理 pass，单独开关可能差异很小，优先按画面偏好。 |
| Subsurface Scattering | 近似皮肤、蜡等材质中的光散射。 | 可能需要附加滤波与缓冲，人物特写更适合测试。 |
| Post-Processing Quality、Effects Quality、Ultra Preset | 成组改变若干特效、着色与滤波。 | 对照时记录实际变动，追查原因优先试可单独变更的项目。 |

来源：[Unreal 后处理](https://dev.epicgames.com/documentation/unreal-engine/post-process-effects-in-unreal-engine)、[Volumetric Fog](https://dev.epicgames.com/documentation/unreal-engine/volumetric-fog-in-unreal-engine)、[Epic Scalability](https://dev.epicgames.com/documentation/unreal-engine/scalability-reference-for-unreal-engine)。

## platform 渲染后端、系统选项与首次卡顿

| 设置 | 底层与画面 | 性能取舍 |
| --- | --- | --- |
| DX11、DX12、Vulkan、旧版/兼容渲染 | API 改变驱动开销、同步、资源管理以及可用效果。 | 同一版本用相同画质、充分预热比较。不同后端切换后可能重新构建着色器。 |
| Shader Precompile、PSO Cache、Shader Cache | 为设备与驱动准备机器可执行的着色器和管线状态。 | 首次、换驱动或更新后预热可能要时间。遇到首次卡顿先看是否会复现。缓存清理仅在有针对性故障证据时考虑。 |
| 资产流送、DirectStorage、高清包 | 从磁盘加载、解压并驻留资产，具体路径受引擎和硬件影响。 | 相关证据需要时序、进程归属或深度轨迹。切勿单看磁盘速度峰值。 |
| GPU 选择、混合显卡与独显直连 | 区分渲染设备、显示输出路由与跨适配器拷贝。 | 确认实际运行设备与供电。笔记本需权衡续航、功耗和温度。 |
| VRS、Adaptive Shading | 在画面区域或绘制对象上降低部分像素着色频率。 | 针对像素着色瓶颈，可能使局部细节损失。兼容与收益按游戏和设备确定。 |
| Windows 窗口游戏优化、覆盖层 | 改变支持的窗口游戏的呈现方式，叠层也可能影响呈现模式。 | 对照帧节奏、延迟和截屏功能。用户偏好的覆盖层可单独对照。 |
| 预设和自动检测 | 游戏基于版本、硬件设默认组合。 | 可作新安装基线。默认值和推荐值随版本改变，记录并复测代表性路线。 |

来源：[Epic PSO 编译](https://dev.epicgames.com/documentation/unreal-engine/avoiding-runtime-shader-compilation-in-unreal-engine)、[Microsoft VRS](https://learn.microsoft.com/windows/win32/direct3d12/vrs)、[微软窗口游戏优化](https://support.microsoft.com/en-us/windows/hardware/display-graphics/optimizations-for-windowed-games-in-windows-11)、[Unreal CPU 与内存](https://dev.epicgames.com/documentation/unreal-engine/common-memory-and-cpu-performance-considerations-in-unreal-engine)。
