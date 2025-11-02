import base64
import os
import subprocess
from datetime import datetime
from typing import Optional

import requests
from bs4 import BeautifulSoup
from fastmcp import FastMCP
from playwright.async_api import async_playwright

# MCPサーバーの初期化
mcp = FastMCP("article-summarizer")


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
        title_text = title.get_text().strip() if title else "タイトルなし"
        
        # メタディスクリプションを取得
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        description = meta_desc.get('content', '').strip() if meta_desc else ""
        
        # 本文を取得（一般的なタグから）
        # article, main, または p タグから本文を抽出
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
            "error": f"URLの取得に失敗しました: {str(e)}",
            "url": url
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"処理中にエラーが発生しました: {str(e)}",
            "url": url
        }

@mcp.tool()
def fetch_and_summarize_article(url: str, max_sentences: int = 5) -> dict:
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

def summarize_text(text: str, max_sentences: int = 5) -> dict:
    if not text or not text.strip():
        return {
            "success": False,
            "error": "テキストが空です"
        }
    
    # 文を分割（。で分割）
    sentences = [s.strip() + '。' for s in text.split('。') if s.strip()]
    
    # 最初のN文を取得
    summary_sentences = sentences[:max_sentences]
    summary = ''.join(summary_sentences)
    
    return {
        "success": True,
        "original_length": len(text),
        "summary_length": len(summary),
        "original_sentences": len(sentences),
        "summary_sentences": len(summary_sentences),
        "summary": summary,
        "compression_ratio": f"{(len(summary) / len(text) * 100):.1f}%"
    }

@mcp.tool()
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
            full_output_path = f"screenshot_{timestamp}_full.png"
            viewport_output_path = f"screenshot_{timestamp}_viewport.png"
        else:
            # 相対パスの場合は絶対パスに変換
            if not os.path.isabs(output_path):
                output_path = os.path.abspath(output_path)
            full_output_path = output_path.replace('.png', '_full.png')
            viewport_output_path = output_path.replace('.png', '_viewport.png')
        
        async with async_playwright() as p:
            # ブラウザを起動（ヘッドレスモード）
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(viewport={'width': 1920, 'height': 1080})
            
            # ページにアクセス（タイムアウトを60秒に延長、domcontentloadedで待機）
            await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            
            # ページの読み込みを少し待つ
            await page.wait_for_timeout(2000)
            
            # フルページスクリーンショットを取得
            full_screenshot_bytes = await page.screenshot(path=full_output_path, full_page=True)
            
            # ビューポートスクリーンショットを取得
            viewport_screenshot_bytes = await page.screenshot(path=viewport_output_path, full_page=False)
            
            # ブラウザを閉じる
            await browser.close()
        
        # ファイルサイズを取得
        full_file_size = os.path.getsize(full_output_path)
        viewport_file_size = os.path.getsize(viewport_output_path)
        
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
                "output_path": full_output_path,
                "file_size": full_file_size,
                "screenshot_base64": full_screenshot_base64
            },
            "viewport_screenshot": {
                "output_path": viewport_output_path,
                "file_size": viewport_file_size,
                "screenshot_base64": viewport_screenshot_base64
            },
            "message": f"両方のスクリーンショットを保存しました: {full_output_path}, {viewport_output_path}"
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"スクリーンショットの取得に失敗しました: {str(e)}",
            "url": url
        }


if __name__ == "__main__":
    # サーバーの起動
    mcp.run()

