# Doom 3 Vertical Connector Study — V1 artifacts

V1 is a targeted evidence pass for future M8.4 work. It reuses D1 brush
measurements, D2 Step/Stair/Platform candidates, D4/D4.1 findings, and D5.1
profile decisions. It revisits original maps only for targeted entity metadata;
it does not rerun the complete dimensional study.

Run from the repository root:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m dmd.tools.doom3_vertical_connectors `
  --doom3-data 'D:\Doom3_DimensionalStudy'
```

Candidate JSONL files retain rejected and unresolved evidence. Measurement
JSONL files contain only fully correlated classifications; empty files are an
intentional result, not missing output. `community_evidence.json` keeps Doom 3
and secondary idTech4 authority labels separate. No source map content is
copied into these copyright-safe derived artifacts.
