# 已确认的学生收件回复范围

权威本地授权：`本地输入绑定键 student_ack_authorization（定义见 公共包LOCAL_INPUTS.md）`。按当前设备已确认授权及暂停状态判断适用性；已确认仍有效的范围无需逐封重复索权。

在当前明确启用且已授权的巡检时段集中回复；此skill本身不创建、恢复或修改automation。先查看现有巡检配置和checkpoint，避免重复处理旧backlog。

先实际将情况呈报用户，再发送下列意思；不能尚未通知却称已转告：

Hi [Name],

I’m [Assistant name], [Instructor name]’s AI assistant, helping with course correspondence. I’ve received your message about [brief topic] and passed it along to [Instructor name]. If any follow-up is needed, they will contact you directly.

Best,
[Assistant name]
AI Assistant to [Instructor name]

需教师决定时写 `passed it along to [Instructor name] for his review. They will contact you directly regarding the request.` 不承诺时间，不表示已批准。

首次或尚未多次与当前AI助手往来须自我介绍；已有多次助手回复可省正文介绍，保留AI署名。用户本人过去回复不等于助手已介绍。

只确认收到与转告；不自动回答实质课程问题，不批准延期、补考、改分、独立完成项目等。附件只确认收到，不称内容合格。无需道歉或训斥，不复述健康/残障细节。默认只回复来信学生；结束感谢和自动通知不循环确认。旧样例不构成回溯补发任务。
