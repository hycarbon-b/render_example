# Lucy 改进后的大理石

这份目录是 `LUCY | Natural Aged Marble` 在 sample 005 里实际生效的参数。`settings.json` 是设定，这一页说明每个数字写在 Blender 的哪里，以及它相对课程导出改了什么。

读数时间是 2026-12-06 01:49（Asia/Shanghai），Blender 4.0.2。两个工程都读过，数字相同：

- `samples/sample-005/sample-005-square.blend`
- `samples/sample-005/sample-005-round.blend`

对象是 `Lucy | marmo statuario`，材质槽是 `LUCY | Natural Aged Marble.001`，节点组是 `LUCY | Natural Aged Marble`。网格没有 UV。这组参数是做 sample 004 时写进节点的，sample 005 原样带了过来。打开这份 JSON 不会改 blend。

## 在 Blender 里改哪

组外面的材质只有一个组实例。八个输入在 Blender 里仍叫 `Socket_0` 到 `Socket_7`，没有中文标签。改实例上的默认值即可，不必拆开节点组。

| 插座 | 含义 | 现在 | 课程导出 |
| --- | --- | --- | --- |
| Socket_0 | 底色 | (0.86, 0.83, 0.76) | (0.807, 0.776, 0.708) |
| Socket_1 | 矿物云反差 | 0.06 | 0.16 |
| Socket_2 | 第一层噪声尺度 | 4 | 4，未改 |
| Socket_3 | 第二层噪声尺度 | 180 | 180，未改 |
| Socket_4 | 粗糙度中心 | 0.33 | 0.5 |
| Socket_5 | 晶体起伏 | 0.035 | 0.1 |
| Socket_6 | 凹凸强度 | 0.08 | 0.15 |
| Socket_7 | 凹凸距离 | 0.0002 m（0.2 mm） | 0.001 m（1 mm） |

组里面的 Principled BSDF 要进 `LUCY | Natural Aged Marble` 再改。下表只列改进后和课程导出不一样、或者必须保持的项。

| 输入 | 现在 | 课程导出 |
| --- | --- | --- |
| Subsurface Weight | 0.9 | 0.032 |
| Subsurface Scale | 0.008 m | 0.008 m，未改 |
| Subsurface Radius | (1.0, 0.4, 0.18) | (1.0, 0.2, 0.1) |
| Subsurface IOR | 1.4 | 1.4，未改 |
| Specular IOR Level | 0.35 | 0.5 |
| IOR | 1.5 | 1.5，未改 |
| Transmission Weight | 0 | 0，未改 |
| Sheen Weight | 0.2 | 0 |
| Sheen Roughness | 0.6 | 0.5 |
| Sheen Tint | (0.90, 0.86, 0.78) | 白 |
| Coat Weight | 0.08 | 0 |
| Coat Roughness | 0.03 | 0.03，未改 |
| Emission Strength | 0 | 0 |

Base Color、Roughness、Normal 都有连线，改它们的未连接默认值不会生效。底色改 Socket_0，粗糙度改 Socket_4 和 Socket_5，凹凸改 Socket_6 和 Socket_7。

组内另外三处常数：

- Ambient Occlusion 的 Distance：0.008 m。课程导出是 0.027 m。
- `Math.006`（Multiply）第二个输入：0.06。课程导出是 0.17。2026-12-04 19:09 的分析页把改之前记成 0.16，现文件里生效的是 0.06。
- `Math.007`（Add）第一个输入：0.94。课程导出是 0.83。0.83 大约压暗 17%，0.94 大约压暗 6%。

`Math.013`（Multiply）真正乘上去的是未连接的第二项 0.09，和课程导出一样。第一项虽然存着 0.03，但那一插座已经连着上游，0.03 不参与计算。

## 没有写进去的一项

笔记里的 Diffuse Roughness 0.25 没有写入。Blender 4.0 的 Principled BSDF 没有这个插座。

## 不在这组里的焦散

雕像上的焦散是材质外面另加的自发光，权重 0.72，只加在相机光线和光泽光线上，再乘大理石底色。它不在这个节点组里，改上面的 Principled 不会关掉焦散。

## 这些数字在做什么

次表面权重 0.9、尺度 8 mm，让翼缘、衣褶和手指透一点暖光，厚的躯干仍然是白的。半径 (1.0, 0.4, 0.18) 让红比蓝走得远。透射权重保持 0，避免整座雕像变成磨砂玻璃。

粗糙度中心收到 0.33，晶体只在这个中心附近浮动 0.035，高光变宽、变淡。Specular IOR Level 0.35 把高光压淡，IOR 仍是 1.5。Sheen 在掠射角加一层暖的绒光。Coat 只留很薄的一层，权重 0.08、粗糙度 0.03。

底色是暖白 (0.86, 0.83, 0.76)。矿物云反差、凹凸和遮蔽都减弱：凹凸距离 0.2 mm、强度 0.08，遮蔽距离 8 mm，褶子里的暗交给次表面，而不是刻成硬边。
