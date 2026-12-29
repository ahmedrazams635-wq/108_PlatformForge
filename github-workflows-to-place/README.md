# Files you need to put in place

The tool that copied this project to your computer is not allowed to write `.github`
folders or `mkdocs.yml`, so four CI workflows and one documentation config (the same for
all three templates) are waiting here. Read them, then run this in PowerShell from
the `108_PlatformForge` folder:

```powershell
$map = @{
  "platform"       = ".github\workflows"
  "python-fastapi" = "templates\python-fastapi\skeleton\.github\workflows"
  "node-service"   = "templates\node-service\skeleton\.github\workflows"
  "web-frontend"   = "templates\web-frontend\skeleton\.github\workflows"
}
foreach ($name in $map.Keys) {
  New-Item -ItemType Directory -Force $map[$name] | Out-Null
  Copy-Item "github-workflows-to-place\$name.yml" "$($map[$name])\ci.yml"
}

foreach ($t in "python-fastapi", "node-service", "web-frontend") {
  Copy-Item "github-workflows-to-place\techdocs-site.yml" "templates\$t\skeleton\mkdocs.yml"
}
```

Then delete this folder. Until the three template files are in place, the template tests
that expect a CI workflow fail, and new applications are generated without one.
