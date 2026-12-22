# 在 OCS 後端的 manage.py shell 裡執行：建測試帳號（密碼只在測試靶有效）
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

User = get_user_model()
# t-reader 是文件建議客戶給 jt-ipam 的那種帳號：內建群組 user（所有 view 權限）；t-none 沒有任何權限
for name, group in (("t-reader", "user"), ("t-agent", "AgentInventory"), ("t-none", None)):
    u, _ = User.objects.get_or_create(username=name)
    u.set_password("Test-Only-1!")
    u.save()
    u.groups.set([Group.objects.get(name=group)] if group else [])
