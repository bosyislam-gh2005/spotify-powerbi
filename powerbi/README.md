# Power BI files

| File | What it is |
|---|---|
| `spotify_dashboard.pbix` | The finished dashboard as a single file. Double-click to open in Power BI Desktop. |
| `measures.tmdl` | All DAX measures as a script. In Power BI Desktop open **TMDL view**, paste it, click **Apply**. |
| `theme.json` | Report theme. *View → Themes → Browse for themes*. |

The same dashboard in project format (text files that Git can diff) is at the repo root:
`SpotifyDashboard.pbip`, `SpotifyDashboard.SemanticModel/`, `SpotifyDashboard.Report/`.

If the report can't find the data, set **Transform data → Edit parameters → DataFolder** to the full path of
your `data\processed\` folder (ending with `\`) and click **Refresh**.
