# TegakiAI Font Studio

iPad（Apple Pencil）やペンタブレットから約370文字を手書きするだけで、**日本語新字体を維持したまま** 残りの常用漢字（約2,050字）を拡散モデル（**FontDiffuser**）で自動生成し、実用的なプロポーショナル日本語フォント（**TTF / WOFF2**）を制作できるエンドツーエンド環境です。

## 特徴
- **iPad 最適化ブラウザ手書きスタジオ (`web/`)**:
  - Apple Pencil 筆圧対応（ボールペン・サインペン風の自然な強弱）、パームリジェクション（「Pencilのみ」モード）、Noto Sans JP 新字体ガイド表示、IndexedDB 自動保存
  - かな・英数字・記号（281字）＋ 部首バランス＆新字体厳選の代表漢字（90字）の計371字を入力して `dataset.zip` を書き出し
- **日本語字形（新字体）維持 AI 生成パイプライン (`pipeline/` & `colab/`)**:
  - 構造ガイドに **Noto Sans JP** を採用し、ユーザー手書き90漢字とペアにして軽量ファインチューニング（Colab Pro L4/A100で約5〜10分、T4で約10〜15分）することで、中国語字形に引っ張られず日本語新字体を維持
  - 100字ごとに Google Drive へ自動保存する中断復帰対応バッチ生成
  - 品質自動スコアリング（インク比率・構造類似度・ノイズ・端クリップ検出）により崩れ候補の漢字を自動抽出
- **プロポーショナル TTF / WOFF2 ビルド & 描き直しループ**:
  - 手書きSVGは無劣化結合、AI生成PNGは VTracer + `skia-pathops` + `fontTools` でクリーンなベジェ曲線へ変換し、文字種ごとの自然な左右余白を自動算出
  - ブラウザの「2. AI生成チェック & 描き直し」モードで `review_bundle.zip` を読み込み、実際のTTFで文章を試し打ちしながら崩れた漢字だけiPadで描き直し → `patch_bundle.zip` を Colab に渡して5秒で再ビルド

## 使い方（3ステップ）
1. **iPad で手書き入力**: GitHub Pages（またはローカル `cd web && npm run dev`）を開き、約371文字を手書きして `dataset.zip` を書き出す
2. **Google Colab Pro で AI 生成**: `dataset.zip` を Google Drive の `MyDrive/TegakiAI/` に置き、`colab/TegakiAI_Font_Generator.ipynb` を Colab（GPU: L4 / A100 / T4）で上から順に実行
3. **チェック & 描き直し**: 出力された `review_bundle.zip` を iPad ブラウザの「2. AI生成チェック & 描き直し」で読み込み、気になる漢字だけ描き直して `patch_bundle.zip` を Colab Step 5 で再ビルド → 完成！
