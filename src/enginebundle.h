#pragma once

#include <QString>

// Extracts the embedded Python codeaid engine + demo fixture from Qt resources
// so the compiled Linux binary runs standalone from any directory.
namespace EngineBundle {

QString ensureExtracted(QString *error = nullptr);
QString findPythonExecutable();

} // namespace EngineBundle
