import asyncio
import base64
import json
import os
import subprocess
from datetime import datetime
from typing import Optional

import requests
from bs4 import BeautifulSoup
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool
from playwright.async_api import async_playwright
from sumy.nlp.tokenizers import Tokenizer
from sumy.parsers.plaintext import PlaintextParser
from sumy.summarizers.lsa import LsaSummarizer

# MCPサーバーの初期化
server = Server("article-summarizer")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """利用可能なツールのリストを返す"""
    return [
        Tool(
            name="fetch_and_summarize_article",
            description="指定されたURLから記事を取得し、要約します",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "取得する記事のURL"
                    },
                    "max_sentences": {
                        "type": "integer",
                        "description": "要約する文の最大数",
                        "default": 5
                    }
                },
                "required": ["url"]
            }
        ),
        Tool(
            name="capture_screenshot",
            description="指定されたURLのスクリーンショットを取得します（フルページとビューポートの両方）",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "スクリーンショットを取得するURL"
                    },
                    "output_path": {
                        "type": "string",
                        "description": "保存先のパス（指定しない場合は自動生成）"
                    }
                },
                "required": ["url"]
            }
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """ツールを実行する"""
    if name == "fetch_and_summarize_article":
        result = await fetch_and_summarize_article(
            arguments["url"],
            arguments.get("max_sentences", 5)
        )
    elif name == "capture_screenshot":
        result = await capture_screenshot(
            arguments["url"],
            arguments.get("output_path")
        )
    else:
        result = {"success": False, "error": f"Unknown tool: {name}"}
    
    return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]


def fetch_article(url: str) -> dict:
    """
    指定されたURLから記事を取得します。
    
    Args:
        url: 取得する記事のURL
    
    Returns:
        記事のタイトル、本文、メタ情報を含む辞書
    """
    try:
        # URLからHTMLを取得
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
        
        # HTMLを解析
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # タイトルを取得
        title = soup.find('title')
        title_text = title.get_text().strip() if title else "No title"
        
        # メタディスクリプションを取得
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        description = meta_desc.get('content', '').strip() if meta_desc else ""
        
        # 本文を取得（一般的なタグから）
        content = ""
        article = soup.find('article')
        if article:
            paragraphs = article.find_all('p')
        else:
            main = soup.find('main')
            if main:
                paragraphs = main.find_all('p')
            else:
                paragraphs = soup.find_all('p')
        
        content = '\n\n'.join([p.get_text().strip() for p in paragraphs if p.get_text().strip()])
        
        # 文字数をカウント
        char_count = len(content)
        
        return {
            "success": True,
            "url": url,
            "title": title_text,
            "description": description,
            "content": content,
            "char_count": char_count,
            "paragraph_count": len(paragraphs)
        }
        
    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "error": f"Failed to retrieve URL: {str(e)}",
            "url": url
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"An error occurred during processing: {str(e)}",
            "url": url
        }

def summarize_text(text: str, max_sentences: int = 5) -> dict:
    """
    テキストを要約します（sumyライブラリを使用したLSA要約）。
    
    Args:
        text: 要約するテキスト
        max_sentences: 抽出する文の最大数（デフォルト: 5）
    
    Returns:
        要約結果を含む辞書
    """
    if not text or not text.strip():
        return {
            "success": False,
            "error": "Text is empty"
        }
    
    # テキストを解析
    try:
        parser = PlaintextParser.from_string(text, Tokenizer("japanese"))
        summarizer = LsaSummarizer()
        summary_sentences = summarizer(parser.document, max_sentences)
        summary = ' '.join([str(sentence) for sentence in summary_sentences])
    except Exception as e:
        # フォールバック: 最初のN文を抽出
        sentences = [s.strip() + '。' for s in text.split('。') if s.strip()]
        summary_sentences = sentences[:max_sentences]
        summary = ''.join(summary_sentences)
    
    # 圧縮率を計算
    compression_ratio = (len(summary) / len(text) * 100) if len(text) > 0 else 0
    
    return {
        "success": True,
        "original_length": len(text),
        "summary_length": len(summary),
        "original_sentences": len(parser.document.sentences) if 'parser' in locals() else len(sentences),
        "summary_sentences": len(summary_sentences),
        "summary": summary,
        "compression_ratio": f"{compression_ratio:.1f}%"
    }

async def fetch_and_summarize_article(url: str, max_sentences: int = 5) -> dict:
    """
    指定されたURLから記事を取得し、要約します。
    
    Args:
        url: 取得する記事のURL
        max_sentences: 要約する文の最大数（デフォルト: 5）
    
    Returns:
        記事情報と要約を含む辞書
    """
    # まず記事を取得
    article_result = fetch_article(url)
    if not article_result.get("success"):
        return article_result
    
    # 取得したコンテンツを要約
    content = article_result.get("content", "")
    summary_result = summarize_text(content, max_sentences)
    
    # 結果を統合
    combined_result = {
        "success": True,
        "url": url,
        "title": article_result.get("title"),
        "description": article_result.get("description"),
        "char_count": article_result.get("char_count"),
        "paragraph_count": article_result.get("paragraph_count"),
        "summary": summary_result
    }
    
    return combined_result

async def capture_screenshot(url: str, output_path: str = None) -> dict:
    """
    指定されたURLのスクリーンショットを取得します（フルページとビューポートの両方）。
    
    Args:
        url: スクリーンショットを取得するURL
        output_path: 保存先のパス（指定しない場合は自動生成）
    
    Returns:
        スクリーンショット情報を含む辞書
    """
    try:
        # 出力パスが指定されていない場合は自動生成
        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_path = f"screenshot_{timestamp}"
        else:
            # 相対パスの場合は絶対パスに変換
            if not os.path.isabs(output_path):
                output_path = os.path.abspath(output_path)
            # 拡張子を除いたベース名を取得
            base_path = output_path.rsplit('.', 1)[0] if '.' in output_path else output_path
        
        full_path = f"{base_path}_full.png"
        viewport_path = f"{base_path}_viewport.png"
        
        async with async_playwright() as p:
            # ブラウザを起動（ヘッドレスモード）
            browser = await p.chromium.launch(headless=True)
            
            # ページを作成
            page = await browser.new_page(viewport={'width': 1920, 'height': 1080})
            
            # ページにアクセス（タイムアウトを60秒に延長、domcontentloadedで待機）
            await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            
            # ページの読み込みを少し待つ
            await page.wait_for_timeout(2000)
            
            # フルページスクリーンショットを取得
            full_screenshot_bytes = await page.screenshot(path=full_path, full_page=True)
            
            # ビューポートスクリーンショットを取得
            viewport_screenshot_bytes = await page.screenshot(path=viewport_path, full_page=False)
            
            # ブラウザを閉じる
            await browser.close()
        
        # ファイルサイズを取得
        full_file_size = os.path.getsize(full_path)
        viewport_file_size = os.path.getsize(viewport_path)
        
        # Base64エンコード（小さい画像の場合）
        full_screenshot_base64 = None
        if full_file_size < 1024 * 1024:  # 1MB未満の場合
            full_screenshot_base64 = base64.b64encode(full_screenshot_bytes).decode('utf-8')
        
        viewport_screenshot_base64 = None
        if viewport_file_size < 1024 * 1024:  # 1MB未満の場合
            viewport_screenshot_base64 = base64.b64encode(viewport_screenshot_bytes).decode('utf-8')
        
        return {
            "success": True,
            "url": url,
            "full_screenshot": {
                "output_path": full_path,
                "file_size": full_file_size,
                "screenshot_base64": full_screenshot_base64
            },
            "viewport_screenshot": {
                "output_path": viewport_path,
                "file_size": viewport_file_size,
                "screenshot_base64": viewport_screenshot_base64
            },
            "message": f"両方のスクリーンショットを保存しました: {full_path}, {viewport_path}"
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"Failed to capture screenshot: {str(e)}",
            "url": url
        }


async def main():
    """メイン関数"""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )


if __name__ == "__main__":
    # サーバーの起動
    asyncio.run(main())

