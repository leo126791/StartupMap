"""自己訓練的模型要用訓練時同一套提示詞，所以直接讀訓練資料夾那一份，避免兩邊不一樣。"""
from aup_deploy.training.common import SYSTEM, user_prompt  # noqa: F401
