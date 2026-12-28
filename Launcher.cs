using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Windows.Forms;
[assembly:AssemblyTitle("EchemLab")]
[assembly:AssemblyProduct("EchemLab")]
[assembly:AssemblyVersion("0.2.0.0")]
class EchemLab {
    [STAThread]
    static int Main(){
        try{
            string baseDir=AppDomain.CurrentDomain.BaseDirectory;
            string key=Assembly.GetExecutingAssembly().ManifestModule.ModuleVersionId.ToString("N");
            string dir=Path.Combine(baseDir,".echem-runtime",key);
            if(!Directory.Exists(dir)){
                string temp=dir+"."+Guid.NewGuid().ToString("N");
                Directory.CreateDirectory(temp);
                using(Stream stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
                using(ZipArchive zip=new ZipArchive(stream,ZipArchiveMode.Read)){
                    zip.ExtractToDirectory(temp);
                }
                Directory.Move(temp,dir);
                new DirectoryInfo(Path.GetDirectoryName(dir)).Attributes |= FileAttributes.Hidden;
            }
            string python=Path.Combine(dir,"pythonw.exe");
            string venv=Path.Combine(baseDir,".venv","Scripts","pythonw.exe");
            if(File.Exists(venv)) python=venv;
            ProcessStartInfo info=new ProcessStartInfo(python,"-E -s -B -X utf8 app.py");
            info.WorkingDirectory=dir;
            info.UseShellExecute=false;
            if(String.IsNullOrEmpty(Environment.GetEnvironmentVariable("ECHEMLAB_HOME"))){
                string data=Path.GetFullPath(Path.Combine(baseDir,"..","EchemLabData"));
                info.EnvironmentVariables["ECHEMLAB_HOME"]=data;
            }
            using(Process p=Process.Start(info)){
                p.WaitForExit();
                if(p.ExitCode!=0) throw new Exception("Application exited: "+p.ExitCode);
            }
            return 0;
        }
        catch(Exception e){
            if(String.IsNullOrEmpty(Environment.GetEnvironmentVariable("ECHEMLAB_SMOKE")))
                MessageBox.Show(e.Message,"EchemLab",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
