"""输入清洗工具 - 防止 SQL 注入、XSS、路径遍历。

模块名采用复数 sanitizers 因为类 Sanitizer 提供一组相关清洗方法。
"""

import re
from typing import Optional


class Sanitizer:
    """用户输入清洗工具类。

    暴露的方法均经过调用方验证，保留的方法：
    - clean_string: 通用字符串清洗（搜索关键词、文本字段）
    - clean_search_keyword: 搜索关键词（额外转义 SQL LIKE 通配符）
    - clean_path: 文件路径清洗（防止目录遍历）
    """

    SQL_DANGEROUS_CHARS = r"[;'\"\\]"

    XSS_DANGEROUS_PATTERNS = [
        r'<script[^>]*>.*?</script>',
        r'javascript:',
        r'on\w+\s*=',
        r'<iframe[^>]*>',
        r'<object[^>]*>',
        r'<embed[^>]*>',
        r'expression\s*\(',
        r'url\s*\(',
    ]

    @classmethod
    def clean_string(cls, value: Optional[str], max_length: int = 255) -> Optional[str]:
        """清洗字符串输入，限制长度，移除控制字符、SQL/XSS 危险模式。"""
        if value is None:
            return None

        if not isinstance(value, str):
            value = str(value)

        value = value[:max_length]

        value = ''.join(char for char in value if ord(char) >= 32 or char in '\n\t\r')

        value = re.sub(cls.SQL_DANGEROUS_CHARS, "", value)

        for pattern in cls.XSS_DANGEROUS_PATTERNS:
            value = re.sub(pattern, '', value, flags=re.IGNORECASE | re.DOTALL)

        return value.strip()

    @classmethod
    def clean_search_keyword(cls, keyword: Optional[str], max_length: int = 100) -> str:
        """清洗搜索关键词：转义 SQL LIKE 通配符 (%, _, \\) + clean_string。"""
        if not keyword:
            return ""

        keyword = cls.clean_string(keyword, max_length)

        keyword = keyword.replace("\\", "\\\\")
        keyword = keyword.replace("%", "\\%")
        keyword = keyword.replace("_", "\\_")

        keyword = ' '.join(keyword.split())

        return keyword

    @classmethod
    def clean_path(cls, path: Optional[str]) -> Optional[str]:
        """清洗文件路径：移除路径遍历（..）与不安全字符，保留合法目录结构。

        返回安全路径（如 "psw-data/users.json"），不安全时返回 None。

        安全规则：
        - 归一化分隔符（\\ → /），移除连续斜杠
        - 移除空段、"."、".." 防止路径遍历
        - 每段仅允许 [a-zA-Z0-9_-.] 字符
        - 拒绝空路径或以非法字符开头的路径
        """
        if not path:
            return None

        # 归一化路径分隔符
        path = path.replace("\\", "/")

        # 移除连续斜杠
        while "//" in path:
            path = path.replace("//", "/")

        # 分割为路径段，过滤掉空段、"."、".."
        segments = [s for s in path.split("/") if s and s not in (".", "..")]

        # 每段只允许安全字符（字母数字、下划线、连字符、点）
        safe_segments: list[str] = []
        for seg in segments:
            clean_seg = re.sub(r'[^\w\-.]', '', seg)
            if not clean_seg or clean_seg != seg:
                continue  # 段包含不安全字符，丢弃该段
            safe_segments.append(clean_seg)

        if not safe_segments:
            return None

        return "/".join(safe_segments)
