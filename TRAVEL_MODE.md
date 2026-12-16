# ✈️ Aergia Studio: Travel & Offline Mode

The Aergia Intelligence Router and Exo Labs are designed to be adaptable. Here is how to keep your cluster running when you are on the move (Hotels, Airports, or Offline).

## 1. The "Aergia Link" (Tailscale VPN)
When you are traveling, devices (Laptop, Mac, iPad) are often on different networks or blocked by "Client Isolation" (like in hotels). To fix this, we use a **Mesh VPN**.

### Setup (One-Time)
> **Note for Surfshark Users**: Surfshark is excellent for *privacy* (hiding your browsing), but meant for connecting to the *Internet*.
> **Tailscale** is different: it is for connecting your devices *to each other* (creating a private virtual cable).
> **You can run both at the same time.** Use Surfshark for protection, and Tailscale to link your Studio nodes.

1.  **Install Tailscale** on all 3 devices:
    *   **Windows**: [Download](https://tailscale.com/download/windows)
    *   **Mac**: App Store or [Download](https://tailscale.com/download/mac)
    *   **iPad**: App Store
2.  **Log in** with the same account (Google/Microsoft) on all devices.
3.  **Active**: You will see green dots next to your devices.

### Connecting in Travel Mode
Instead of the local `192.168.0.x` IP, you will use the **Tailscale IP**.
1.  Open Tailscale on Windows -> Copy the IP (starts with `100.x.y.z`).
2.  **On Mac/iPad**:
    ```bash
    # Connect using the Tailscale IP
    exo --connect-to 100.x.y.z:52415
    ```
3.  **On Dashboard**: Enter `100.x.y.z` in the Hermes "Link to Peer" box.

**Benefit**: This works **anywhere** (Hotel, Starbucks, 5G Hotspot) without changing settings.

---

## 2. "Solo Mode" (On-Board Resources)
If you cannot connect your other devices, Aergia automatically adapts.

### How it works
1.  **Launch Exo**: Run `LAUNCH_EXO_MASTER.bat` on your main Windows Laptop.
2.  **No Peers?**: If the Mac/iPad are missing, Exo simply runs the models **locally** on your NVIDIA GPU.
    *   *Note: Performance will be slower than the full cluster, but functionality is identical.*
3.  **Router Intelligence**: The Intelligence Router detects if Cloud APIs (OpenRouter) are unreachable.
    *   If **Offline**: The policy automatically routes "Reasoning" and "Coding" tasks to **Exo Local**.
    *   You don't need to change any settings. Just launch and go.

### Optimizing for Solo Flight
If you know you will be offline:
1.  Ensure you have downloaded the models you need *before* leaving:
    ```powershell
    # Run this in WSL to cache weights
    exo run llama-3.1-8b-instruct
    ```
2.  Your "On-Board" coach and strategist will run entirely on your local hardware.
