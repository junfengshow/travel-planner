# 旅行助手页面

从首页进入 `/travel-agent` 聊天页，用自然语言规划旅行。可以补充需求、修改上一版行程、停止回复或新开对话。页面通过旅行助手 API 接收流式回复，并在对话中展示完整行程。

从左侧导航新建或切换会话，也可打开模型配置。发出第一条消息后会话出现在列表，保存在当前浏览器。切换会话会结束当前回复，并保留已经收到的内容。

会话列表中每行右侧的删除按钮可一并清除当前浏览器里的聊天记录和服务端执行过程。

同一会话可在「对话」和「执行过程」之间切换。执行过程按轮次展示输入、工具、输出、耗时与模型服务返回的 Token，已经在进行的回复可以继续生成。

「模型配置」右侧的「Agent 详情」可查看 Agent 关系和工具参数，也可修改规划提示词及对话补充提示词。

## 首页配图

配图位于 [agent-lake-pavilion.jpg](../../public/agent-lake-pavilion.jpg)，使用内置 ImageGen 生成。

> Use case: photorealistic-natural. Asset type: wide 3:1 hero banner for a Chinese travel planning app. Create a single editorial destination photograph inspired by Hangzhou West Lake, China, showing a small traditional Chinese lakeside pavilion on the right third, still blue-green lake and gentle wooded hills dissolving into atmospheric mist, willow foliage only at the right edge. Compose for a panoramic crop through the middle of the landscape; keep the left half calm and low contrast with uninterrupted sky/water for white UI copy added separately. Natural overcast spring morning, restrained palette of slate blue, forest green and cool teal, fine realistic detail, premium travel magazine landscape photography. No people, no lettering, no logos, no added borders.
