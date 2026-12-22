using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Launcher {
    [STAThread]
    static void Main() {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(dir, @".venv\Scripts\pythonw.exe");
        if (!File.Exists(python)) {
            MessageBox.Show("Install the local dependencies listed in README.md first.", "rav");
            return;
        }
        Process.Start(new ProcessStartInfo(python, "browser.py") { WorkingDirectory = dir, UseShellExecute = false });
    }
}