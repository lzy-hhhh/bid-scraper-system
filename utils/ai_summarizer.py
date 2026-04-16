"""
bid-scraper-system / utils / ai_summarizer.py
==============================================
AI 摘要生成模块，使用千问大模型读取文件并生成摘要。

配置说明：
- 模型：qwen3-coder-next（3-5 秒完成单条公告摘要）
- API 端点：https://coding.dashscope.aliyuncs.com/v1
- 配置来源：config.settings.json 或环境变量
"""

from pathlib import Path


def get_api_config() -> dict:
    """从 config.config 模块获取 API 配置"""
    from config.config import get_api_config
    return get_api_config()


def read_file_content(file_path: str) -> str:
    """
    读取文件内容，支持 PDF、Word、Excel、ZIP/RAR 压缩包。
    返回文本内容。
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _read_pdf(file_path)
    elif suffix in [".doc", ".docx"]:
        return _read_word(file_path)
    elif suffix in [".xls", ".xlsx"]:
        return _read_excel(file_path)
    elif suffix in [".zip", ".rar", ".7z"]:
        return _read_archive(file_path)
    elif suffix == ".txt":
        return path.read_text(encoding="utf-8")
    else:
        return f"[不支持的文件格式：{suffix}]"


def _read_archive(file_path: str) -> str:
    """读取压缩包内的文件内容（支持嵌套压缩包递归解压）"""
    import subprocess
    import shutil

    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix not in [".zip", ".rar", ".7z"]:
        return "[不支持的压缩格式]"

    # 解压目录（与压缩包同目录）
    extract_dir = path.parent

    try:
        # 递归解压：解压后检查是否有新的压缩包，继续解压直到没有为止
        max_iterations = 5  # 最多解压 5 层，防止无限循环
        iteration = 0

        while iteration < max_iterations:
            iteration += 1

            # 找到当前目录下的所有压缩包
            zip_files = list(extract_dir.glob("*.zip")) + list(extract_dir.glob("*.rar")) + list(extract_dir.glob("*.7z"))
            if not zip_files:
                break  # 没有压缩包了，结束

            for zip_file in zip_files:
                # 用 PowerShell 解压（绕过 Python zipfile 的文件名编码校验）
                cmd = f'powershell -Command "Expand-Archive -Path \'{zip_file}\' -DestinationPath \'{extract_dir}\' -Force"'
                result = subprocess.run(cmd, shell=True, capture_output=True)

                if result.returncode != 0:
                    # 解压失败，跳过这个文件
                    continue

                # 删除已解压的压缩包
                try:
                    zip_file.unlink()
                except Exception:
                    pass

        # 读取解压后的文件（PDF、Word、Excel、TXT）
        text_parts = []
        for f in extract_dir.rglob('*'):
            if f.is_file() and f.suffix.lower() in ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt'):
                try:
                    content = read_file_content(str(f))
                    if content and not content.startswith('['):
                        text_parts.append(f"=== {f.name} ===\n{content}\n")
                except Exception:
                    pass

        if text_parts:
            return "\n".join(text_parts)
        else:
            return "[压缩包内未找到可读取的文档文件]"

    except Exception as e:
        return f"[读取压缩包失败：{e}]"

    # 注意：不再清理解压目录，文件保留供后续查看


def _read_pdf(file_path: str) -> str:
    """读取 PDF 文件"""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        return text
    except ImportError:
        # 如果没有 PyMuPDF，尝试用 pdfplumber
        try:
            import pdfplumber
            text = ""
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text += page.extract_text() or ""
            return text
        except ImportError:
            return "[需要安装 PyMuPDF 或 pdfplumber 来读取 PDF]"


def _read_word(file_path: str) -> str:
    """读取 Word 文件"""
    try:
        from docx import Document
        doc = Document(file_path)
        text = "\n".join([para.text for para in doc.paragraphs])
        return text
    except ImportError:
        return "[需要安装 python-docx 来读取 Word 文件]"


def _read_excel(file_path: str) -> str:
    """读取 Excel 文件"""
    try:
        import pandas as pd
        df = pd.read_excel(file_path, sheet_name=None)
        text_parts = []
        for sheet_name, sheet_df in df.items():
            text_parts.append(f"=== 工作表：{sheet_name} ===")
            text_parts.append(sheet_df.to_string())
        return "\n\n".join(text_parts)
    except ImportError:
        return "[需要安装 pandas 和 openpyxl 来读取 Excel 文件]"


def summarize_content(content: str, title: str = "", max_length: int = 150, api_config: dict = None) -> str:
    """
    使用千问大模型生成结构化摘要（httpx 同步请求，调用千问原生 API）。

    支持直接处理原始页面文本（含导航噪音），由 AI 自动过滤。

    参数:
        content: 文件内容（可以是原始页面文本，包含导航噪音）
        title: 公告标题（用于上下文）
        max_length: 摘要最大长度（默认 150 字，强制限制）
        api_config: API 配置字典（可选，默认从配置加载）

    返回:
        生成的结构化摘要
    """
    if not content or content.startswith("["):
        return ""  # 返回空字符串，让调用方知道没有内容

    # 使用传入的配置或加载默认配置
    if api_config is None:
        api_config = get_api_config()

    # 截取内容，避免太长
    if len(content) > 8000:
        content = content[:8000] + "\n... (内容已截断)"

    prompt = f"""你是一个招标公告摘要生成器。请阅读以下公告内容，提取关键信息并输出**恰好 4 行**的摘要。

**输入信息**：
- 公告标题：{title}
- 公告内容：
{content}

**输出要求**（必须严格遵守）：
直接输出 4 行，每行格式如下：
【采购人】<采购单位名称>
【预算】<金额>万元 或 未公开
【截止时间】YYYY-MM-DD 或 未公布
【核心内容】<概括主要内容，可包含采购范围、特殊要求、资质条件等>

**严格禁止**：
- 不要输出"公告标题"、"公告日期"等任何额外信息
- 不要输出分隔线、等号、破折号等装饰符号
- 不要输出额外的字段名

**字数约束**：
- 总字数不超过 150 字
- 【核心内容】可以分段描述多项内容，但需控制在字数限制内

只输出上述 4 行，不要任何其他文字。"""

    # 获取配置参数
    api_key = api_config.get("api_key", "")
    api_base = api_config.get("api_base", "https://coding.dashscope.aliyuncs.com/v1")
    model = api_config.get("model", "qwen3-coder-next")
    timeout_sec = api_config.get("timeout_sec", 120)
    max_retries = api_config.get("max_retries", 2)

    if not api_key:
        return "[AI 摘要生成失败：API Key 未配置]"

    # 使用 httpx 同步请求，带重试机制
    import httpx

    retry_count = 0
    last_error = None

    while retry_count <= max_retries:
        try:
            with httpx.Client(
                timeout=httpx.Timeout(timeout_sec, connect=10.0),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            ) as client:
                response = client.post(
                    f"{api_base}/chat/completions",
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": 200,  # 150 字中文约需 200 tokens
                        "temperature": 0.3,
                    },
                )
                response.raise_for_status()
                result = response.json()
                return result["choices"][0]["message"]["content"].strip()

        except httpx.ReadTimeout:
            last_error = "请求超时"
            retry_count += 1
            if retry_count <= max_retries:
                import time
                time.sleep(1 * retry_count)  # 递增延迟
                continue
            return f"[AI 摘要生成失败：请求超时（重试{max_retries}次后仍失败）]"

        except httpx.HTTPStatusError as e:
            last_error = f"HTTP 错误：{e.response.status_code}"
            retry_count += 1
            if retry_count <= max_retries:
                import time
                time.sleep(1 * retry_count)
                continue
            return f"[AI 摘要生成失败：{last_error}]"

        except Exception as e:
            last_error = str(e)
            retry_count += 1
            if retry_count <= max_retries:
                import time
                time.sleep(1 * retry_count)
                continue
            return f"[AI 摘要生成失败：{last_error}]"

    return f"[AI 摘要生成失败：{last_error}]"


def summarize_file(file_path: str, title: str = "", api_config: dict = None) -> str:
    """
    读取文件并生成摘要（一站式接口）。
    """
    content = read_file_content(file_path)
    return summarize_content(content, title, api_config=api_config)


if __name__ == "__main__":
    # 测试
    print("AI 摘要模块已加载")
    config = get_api_config()
    print(f"API Key: {config['api_key'][:20]}...")
    print(f"API Base: {config['api_base']}")
    print(f"Model: {config['model']}")
    print(f"Timeout: {config.get('timeout_sec', 120)}s")
    print(f"Max Retries: {config.get('max_retries', 2)}")
