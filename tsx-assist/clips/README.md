# Real Commute Clips Folder (`tsx-assist/clips/`)

Drop recorded `.mp4` or `.mov` dashcam clips here (for example, Hampton–Gloucester US-17 / Coleman Bridge commute video) to process them locally with TSX Assist.

## Recording Safety Protocol (Mandatory)
- Mount your phone securely on the windshield/dash **before** putting the car in Drive.
- Start recording **before** driving; **never** touch, adjust, or handle the phone while the vehicle is moving.
- Review processed logs and the dashboard **only while parked**.

## Running the Detector on a Real Clip
```bash
cd tsx-assist
python -m engine.detector clips/hampton_gloucester_commute.mp4 --source-label REAL_COMMUTE
```

Any `.mp4` or `.mov` file placed in this folder also appears automatically in the TSX Assist Dashboard clip selector.
