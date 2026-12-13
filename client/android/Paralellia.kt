package online.fujinet.go.intv

import android.app.Application
import android.util.AtomicFile
import java.io.File
import online.fujinet.go.intv.settings.MachineSettingsStore

/** Prepare the same cartridge, system firmware and master-list key as the desktop launcher. */
class Paralellia : Application() {
    override fun onCreate() {
        super.onCreate()
        val root = File(filesDir, "intv")
        val cart = File(root, "carts/paralellia.bin")
        install("intv-fujinet-controller.bin", cart)
        install("intv-fujinet-controller.cfg", File(root, "carts/paralellia.cfg"))
        install("miniexec.bin", File(root, "roms/exec.bin"))
        install("minigrom.bin", File(root, "roms/grom.bin"))
        val keys = File(root, "fujinet/SD/FujiNet")
        install("origin", File(keys, "494d0102.key"))
        // This firmware returns a read error for a missing AppKey. An empty
        // AppKey tells the ROM to register. createNewFile preserves existing heroes.
        for (realm in 1..99) {
            val key = (16 + realm).toString(16).padStart(2, '0')
            File(keys, "494d01${key}.key").createNewFile()
        }
        MachineSettingsStore(this).apply {
            cartPath = cart.absolutePath
            cartName = "Paralellia"
        }
    }

    private fun install(asset: String, dest: File) {
        val bytes = assets.open("paralellia/$asset").use { it.readBytes() }
        if (dest.isFile && dest.readBytes().contentEquals(bytes)) return
        dest.parentFile!!.mkdirs()
        val file = AtomicFile(dest)
        val stream = file.startWrite()
        try {
            stream.write(bytes)
            file.finishWrite(stream)
        } catch (error: Throwable) {
            file.failWrite(stream)
            throw error
        }
    }
}
