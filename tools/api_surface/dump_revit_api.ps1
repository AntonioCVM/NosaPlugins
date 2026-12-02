# Rebuilds revit_api_2024_2027.json.gz (names of public Revit API types and members)
# from the metadata of the installed DLLs. Loads no Revit code. PowerShell 7.
#   pwsh -File tools/api_surface/dump_revit_api.ps1
param([string]$RevitRoot = 'C:\Program Files\Autodesk')
$ErrorActionPreference = 'Stop'
$code = @'
using System.IO;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

public static class ApiNames
{
    static string FullName(MetadataReader r, TypeDefinition t)
    {
        var n = r.GetString(t.Name);
        var d = t.GetDeclaringType();
        if (!d.IsNil) return FullName(r, r.GetTypeDefinition(d)) + "." + n;
        return r.GetString(t.Namespace) + "." + n;
    }

    static string BaseName(MetadataReader r, EntityHandle h)
    {
        if (h.IsNil) return "";
        if (h.Kind == HandleKind.TypeDefinition) return FullName(r, r.GetTypeDefinition((TypeDefinitionHandle)h));
        if (h.Kind != HandleKind.TypeReference) return "";
        var tr = r.GetTypeReference((TypeReferenceHandle)h);
        return r.GetString(tr.Namespace) + "." + r.GetString(tr.Name);
    }

    // "type\tbase\t" for a type, "type\t\tmember" for a member
    public static List<string> Dump(string path)
    {
        var output = new List<string>();
        using (var s = File.OpenRead(path))
        using (var pe = new PEReader(s))
        {
            var r = pe.GetMetadataReader();
            foreach (var th in r.TypeDefinitions)
            {
                var t = r.GetTypeDefinition(th);
                var vis = t.Attributes & TypeAttributes.VisibilityMask;
                if (vis != TypeAttributes.Public && vis != TypeAttributes.NestedPublic) continue;
                var tn = FullName(r, t);
                if (!tn.StartsWith("Autodesk.")) continue;
                output.Add(tn + "\t" + BaseName(r, t.BaseType) + "\t");
                foreach (var mh in t.GetMethods())
                {
                    var m = r.GetMethodDefinition(mh);
                    var acc = m.Attributes & MethodAttributes.MemberAccessMask;
                    if (acc != MethodAttributes.Public && acc != MethodAttributes.Family) continue;
                    var n = r.GetString(m.Name);
                    if (n.StartsWith(".") || n.StartsWith("add_") || n.StartsWith("remove_") || n.StartsWith("op_")) continue;
                    // indexed properties are called as get_Name(...) from Python
                    output.Add(tn + "\t\t" + n);
                }
                foreach (var ph in t.GetProperties())
                {
                    var p = r.GetPropertyDefinition(ph);
                    var acc = p.GetAccessors();
                    foreach (var a in new[] { acc.Getter, acc.Setter })
                    {
                        if (a.IsNil) continue;
                        var am = r.GetMethodDefinition(a).Attributes & MethodAttributes.MemberAccessMask;
                        if (am == MethodAttributes.Public || am == MethodAttributes.Family) { output.Add(tn + "\t\t" + r.GetString(p.Name)); break; }
                    }
                }
                foreach (var eh in t.GetEvents()) output.Add(tn + "\t\t" + r.GetString(r.GetEventDefinition(eh).Name));
                foreach (var fh in t.GetFields())
                {
                    var f = r.GetFieldDefinition(fh);
                    if ((f.Attributes & FieldAttributes.FieldAccessMask) != FieldAttributes.Public) continue;
                    var n = r.GetString(f.Name);
                    if (n != "value__") output.Add(tn + "\t\t" + n);
                }
            }
        }
        return output;
    }
}
'@
Add-Type -TypeDefinition $code -ReferencedAssemblies System.Reflection.Metadata, System.Collections.Immutable, System.Collections, System.IO, System.Memory, System.Runtime

$ordinal = [StringComparer]::Ordinal
$types = [System.Collections.Generic.SortedDictionary[string, object]]::new($ordinal)
$bit = 1
foreach ($year in 2024, 2025, 2026, 2027) {
    foreach ($dll in 'RevitAPI.dll', 'RevitAPIUI.dll') {
        $path = Join-Path $RevitRoot "Revit $year\$dll"
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing $path - all four years are needed" }
        foreach ($line in [ApiNames]::Dump($path)) {
            $name, $base, $member = $line.Split("`t")
            if (-not $types.ContainsKey($name)) {
                $types[$name] = [ordered]@{ y = 0; b = ''; m = [System.Collections.Generic.SortedDictionary[string, int]]::new($ordinal) }
            }
            $entry = $types[$name]
            if ($member) {
                $old = 0
                [void]$entry.m.TryGetValue($member, [ref]$old)
                $entry.m[$member] = $old -bor $bit
            } else {
                $entry.y = $entry.y -bor $bit
                if ($base) { $entry.b = $base }
            }
        }
    }
    Write-Output "$year read"
    $bit = $bit * 2
}

$json = ConvertTo-Json -InputObject $types -Depth 4 -Compress
$target = Join-Path $PSScriptRoot 'revit_api_2024_2027.json.gz'
$stream = [IO.File]::Create($target)
$gzip = [IO.Compression.GZipStream]::new($stream, [IO.Compression.CompressionLevel]::SmallestSize)
$bytes = [Text.Encoding]::UTF8.GetBytes($json)
$gzip.Write($bytes, 0, $bytes.Length)
$gzip.Dispose()
$stream.Dispose()
Write-Output "$($types.Count) types -> $target"
