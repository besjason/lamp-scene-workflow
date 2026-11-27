# 仓库与本地数据

仓库只同步制作方法、提示词、通用脚本和无真实素材的示例配置。inputs、output、generated_images、local、history及图片默认忽略，不提交产品源图、客户成品、聊天记录、绝对电脑路径或登录凭据。

日常使用时把本地配置放在local，或命名为examples/jobs.local.json并手动确认其仍被忽略后再提交。不要使用git add -f把凭据或产品素材加入仓库。

建议每次提交前检查：

```powershell
git status --short
git diff --cached --stat
git diff --cached
```

提交只包含经过检查的文档和脚本。不要上传原工作区的.git历史、.runtime、.tools或整套output。

首次发布需要你选择仓库位置与公开/私有属性，并在自己的GitHub账号完成登录。不要把密码、个人访问令牌或验证码发到聊天中。登录后可使用正常Git客户端推送；本仓库脚本不读取或保存GitHub凭据。

当前整理版本没有附加开源许可证；如以后决定公开并允许他人再利用，再由所有者选择适合的许可证。
