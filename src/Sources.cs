// Where the asset-set files come from. Two complete sources (GitHub releases and gameremix.pro): an error or a long slow stretch moves the download to
// the other one, continuing the same .part file. Plus: the set list built into the program (works with no server at all) and import of hand-downloaded zips.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;

namespace DDFixTool
{
    class SlowDownloadEx : Exception { public readonly double Speed; public SlowDownloadEx(double speed) : base("slow download") { Speed = speed; } }

    static class Sources
    {
        public const string ArchivesUrl = "https://github.com/s-lexer/gameremix-assets/releases/tag/offline-packs";
        public const string ArchivesMirrorUrl = "https://gameremix.pro/offline/";
        public const int Auto = 0, Site = 1, GitHub = 2;
        static int choice = -1, preferred = GitHub; static bool bothSlow;
        static string ChoiceFile { get { return Path.Combine(App.DataDir, "source.txt"); } }
        public static int Choice
        {
            get
            {
                if (choice < 0) { choice = Auto; try { int v; if (File.Exists(ChoiceFile) && int.TryParse(File.ReadAllText(ChoiceFile).Trim(), out v) && v >= Auto && v <= GitHub) choice = v; } catch (Exception) { } }
                return choice;
            }
            set { choice = value; bothSlow = false; if (!App.ReadOnly) try { File.WriteAllText(ChoiceFile, value.ToString()); } catch (Exception) { } }
        }

        // the watchdog: slower than MinSpeed over a whole window. Env overrides are for the tests.
        public static int MinSpeed { get { return EnvInt("OGF_SLOW_BPS", 200 * 1024); } }
        public static int WindowSec { get { return EnvInt("OGF_SLOW_SEC", 20); } }
        static int EnvInt(string n, int d) { int v; return int.TryParse(Environment.GetEnvironmentVariable(n), out v) ? v : d; }

        public static void Download(string github, string site, string part, long size, Func<bool> cancelled, Action<long, long> progress, Action<string> log)
        {
            if (github == null) { Net.DownloadResume(site, part, size, cancelled, progress); return; }
            int c = Choice, first = c == Auto ? preferred : c, second = first == GitHub ? Site : GitHub;
            string a = first == GitHub ? github : site, b = first == GitHub ? site : github;
            double speedA;
            try { Net.DownloadResume(a, part, size, cancelled, progress, c == Auto && !bothSlow); return; }
            catch (CancelledEx) { throw; }
            catch (SlowDownloadEx s) { speedA = s.Speed; log("assets: source " + first + " is slow (" + (int)(s.Speed / 1024) + " KB/s), trying the other one"); }
            catch (Exception ex) { log("assets: source " + first + " failed (" + ex.Message + "), trying the other one"); Net.DownloadResume(b, part, size, cancelled, progress); preferred = second; return; }
            try { Net.DownloadResume(b, part, size, cancelled, progress, true); preferred = second; }
            catch (CancelledEx) { throw; }
            catch (SlowDownloadEx s) { bothSlow = true; preferred = s.Speed > speedA ? second : first; Net.DownloadResume(preferred == second ? b : a, part, size, cancelled, progress); }
            catch (Exception ex) { bothSlow = true; log("assets: source " + second + " failed (" + ex.Message + ")"); Net.DownloadResume(a, part, size, cancelled, progress); }
        }
    }

    partial class AssetSets
    {
        // the manifests this release was built with: trusted (they are part of the program), used when no server answers
        List<AssetManifest> BuiltIn()
        {
            List<AssetManifest> l = new List<AssetManifest>(); Assembly asm = Assembly.GetExecutingAssembly();
            foreach (string n in asm.GetManifestResourceNames())
            {
                if (!n.StartsWith("set_")) continue;
                try
                {
                    using (StreamReader r = new StreamReader(asm.GetManifestResourceStream(n), Encoding.UTF8))
                    {
                        AssetManifest m = AssetManifest.Parse(r.ReadToEnd(), DefaultBase + GameId + "/" + n.Substring(4) + "/manifest.txt");
                        if (m.Game == GameId) l.Add(m);
                    }
                }
                catch (Exception ex) { Log("assets: built-in " + n + ": " + ex.Message); }
            }
            return l;
        }

        // Hand-downloaded archives: every entry that matches a known set file by name and SHA-256 goes into the download cache; Apply then needs no network.
        public int Import(string[] zips, List<AssetManifest> known, AssetProgress p, Func<bool> cancelled)
        {
            Dictionary<string, List<KeyValuePair<AssetManifest, AssetFile>>> want = new Dictionary<string, List<KeyValuePair<AssetManifest, AssetFile>>>(StringComparer.OrdinalIgnoreCase);
            foreach (AssetManifest m in known) foreach (AssetFile f in m.Files)
            {
                string flat = f.Url.Replace('\\', '/').Replace("/", "__"); List<KeyValuePair<AssetManifest, AssetFile>> l;
                if (!want.TryGetValue(flat, out l)) want[flat] = l = new List<KeyValuePair<AssetManifest, AssetFile>>();
                l.Add(new KeyValuePair<AssetManifest, AssetFile>(m, f));
            }
            int added = 0;
            foreach (string zip in zips)
                using (FileStream fs = new FileStream(zip, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (ZipArchive z = new ZipArchive(fs, ZipArchiveMode.Read))
                    foreach (ZipArchiveEntry e in z.Entries)
                    {
                        if (cancelled != null && cancelled()) throw new CancelledEx();
                        List<KeyValuePair<AssetManifest, AssetFile>> l; if (!want.TryGetValue(e.Name, out l)) continue;
                        if (p != null) p(e.Name, 0, 0);
                        foreach (KeyValuePair<AssetManifest, AssetFile> kv in l)
                        {
                            AssetFile f = kv.Value; if (e.Length != f.CSize) continue;
                            string cf = CachePath(CacheDir(kv.Key), f), tmp = cf + ".import";
                            if (File.Exists(cf) && Net.Sha256File(cf) == f.CSha) { added++; continue; }
                            Directory.CreateDirectory(Path.GetDirectoryName(cf));
                            using (Stream s = e.Open()) using (FileStream o = new FileStream(tmp, FileMode.Create, FileAccess.Write))
                            {
                                byte[] buf = new byte[65536]; long total = 0; int k;
                                while ((k = s.Read(buf, 0, buf.Length)) > 0) { total += k; if (total > f.CSize) break; o.Write(buf, 0, k); }
                            }
                            if (Net.Sha256File(tmp) != f.CSha) { File.Delete(tmp); continue; }
                            if (File.Exists(cf)) File.Delete(cf); File.Move(tmp, cf); added++;
                        }
                    }
            return added;
        }
    }
}
