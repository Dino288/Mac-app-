set appPath to POSIX path of (path to me)
set projectFolder to do shell script "dirname " & quoted form of appPath
set pythonPath to "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
do shell script "cd " & quoted form of projectFolder & " && " & quoted form of pythonPath & " flow_math_app.py > flowmath-launch.log 2>&1 &"
