# myFirstMcp

記事取得・要約・スクリーンショット機能を提供するMCPサーバーです。fastmcpと公式MCPライブラリの2つの実装を提供します。

## 機能

このサーバーは以下のツールを提供します：

### 1. fetch_and_summarize_article

指定したURLから記事を取得し、要約します。

**パラメータ:**

- `url`: 記事のURL
- `max_sentences` (オプション): 要約する文の最大数（デフォルト: 5）

**戻り値:** 記事情報と要約を含む辞書

### 2. capture_screenshot

Webページのスクリーンショットを撮影します（フルページとビューポートの両方）。

**パラメータ:**

- `url`: WebページのURL
- `output_path` (オプション): 保存先パス（指定しない場合は自動生成）

**戻り値:** スクリーンショット情報を含む辞書

## 実装バージョン

### fastmcpバージョン (mcp_main_fatmcp.py)

- fastmcpライブラリを使用
- シンプルな要約機能（最初のN文を抽出）

### 公式MCPバージョン (mcp_main_officialmcp.py)

- 公式MCPライブラリを使用
- sumyライブラリを使用した高度なLSA要約アルゴリズム

## インストール

### 依存関係のインストール

```bash
pip install -e .
```

または

```bash
uv sync
```

### Playwrightのセットアップ

初回のみ実行してください：

```bash
playwright install chromium
```

## 使い方

### サーバーの起動

#### fastmcpバージョンの起動

```bash
uv run mcpTools/mcp_main_fatmcp.py
```

#### 公式MCPバージョンの起動

```bash
uv run mcpTools/mcp_main_officialmcp.py
```

### VS Codeでの設定

`.vscode/mcp.json` に以下のように設定してください：

```json
{
    "servers": {
        "mcp-server-fastmcp": {
            "type": "stdio",
            "command": "uv",
            "args": [
                "--directory",
                "${workspaceFolder}",
                "run",
                "mcpTools/mcp_main_fatmcp.py"
            ]
        },
        "mcp-server-official": {
            "type": "stdio",
            "command": "uv",
            "args": [
                "--directory",
                "${workspaceFolder}",
                "run",
                "mcpTools/mcp_main_officialmcp.py"
            ]
        }
    }
}
```

## 必要なパッケージ

- Python 3.11以上
- fastmcp>=2.13.0.2
- mcp>=1.0.0
- requests>=2.31.0
- beautifulsoup4>=4.12.0
- playwright>=1.40.0
- sumy>=0.11.0
