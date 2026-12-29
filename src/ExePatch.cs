// 1.0.0.61 (the Russian Steam / retail div.exe) -> 1.0.0.62: a small embedded delta applied to the player's own exe.
// Format (gzip): "GRD1", sha256 of the source, sha256 of the result, int32 result length, then ops: 1 = copy(int32 offset, int32 length) from the source,
// 2 = add(int32 length, bytes), 0 = end. Made by tools/make_exe_delta.py.
using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;

namespace DDFixTool
{
    static class ExeDelta
    {
        public const string OldSha = "90599ac1c2f9cc48bf83aedb9850ba5b487b487e286d3b26c6e7967f0d928e68";
        public const int OldSize = 2892032;

        public static byte[] Apply(byte[] src, Stream delta)
        {
            using (GZipStream z = new GZipStream(delta, CompressionMode.Decompress))
            using (BinaryReader r = new BinaryReader(z))
            {
                if (new string(r.ReadChars(4)) != "GRD1") throw new InvalidDataException("delta: magic");
                string from = Net.Hex(r.ReadBytes(32)), to = Net.Hex(r.ReadBytes(32));
                if (Net.Sha256Bytes(src) != from) throw new InvalidDataException(U.R("Этот div.exe не та версия 1.0.0.61, для которой сделан патч. Ничего не изменено.", "This div.exe is not the 1.0.0.61 the patch was made for. Nothing was changed."));
                byte[] o = new byte[r.ReadInt32()]; int at = 0;
                for (byte op = r.ReadByte(); op != 0; op = r.ReadByte())
                {
                    if (op == 1) { int off = r.ReadInt32(), len = r.ReadInt32(); Buffer.BlockCopy(src, off, o, at, len); at += len; }
                    else { byte[] b = r.ReadBytes(r.ReadInt32()); Buffer.BlockCopy(b, 0, o, at, b.Length); at += b.Length; }
                }
                if (at != o.Length || Net.Sha256Bytes(o) != to) throw new InvalidDataException(U.R("Патч дал неверный результат. Ничего не изменено.", "The patch produced a wrong result. Nothing was changed."));
                return o;
            }
        }
    }

    partial class Core
    {
        string Old61Path { get { return Path.Combine(BakDir, "div.exe.1061"); } }
        string old61Key; bool old61;
        public bool ExeOld   // the game has the exact 1.0.0.61 exe the delta is made for
        {
            get
            {
                if (!HasGame) return false;
                FileInfo fi = new FileInfo(Exe); if (fi.Length != ExeDelta.OldSize) return false;
                string key = Exe + "|" + fi.LastWriteTimeUtc.Ticks;
                if (key != old61Key) { try { old61 = Net.Sha256File(Exe) == ExeDelta.OldSha; old61Key = key; } catch (IOException) { return false; } }
                return old61;
            }
        }
        public void PatchExe()
        {
            if (GameRunning()) throw new InvalidOperationException(L.T("running"));
            byte[] src = File.ReadAllBytes(Exe), o;
            using (Stream d = Assembly.GetExecutingAssembly().GetManifestResourceStream("delta_1061")) o = ExeDelta.Apply(src, d);
            Directory.CreateDirectory(BakDir);
            if (!File.Exists(Old61Path) || Net.Sha256File(Old61Path) != ExeDelta.OldSha) File.WriteAllBytes(Old61Path, src);
            AtomicWrite(Exe, o); Log("div.exe patched 1.0.0.61 -> 1.0.0.62");
        }
        // "Revert all": the player's own 1.0.0.61 comes back, only over a clean 1.0.0.62 (every fix already taken out)
        public void RestoreOldExe()
        {
            if (!HasGame || !File.Exists(Old61Path) || Net.Sha256File(Exe) != ExeOrigSha) return;
            byte[] b = File.ReadAllBytes(Old61Path); if (Net.Sha256Bytes(b) != ExeDelta.OldSha) return;
            AtomicWrite(Exe, b); Log("div.exe: 1.0.0.61 restored");
        }
    }
}
