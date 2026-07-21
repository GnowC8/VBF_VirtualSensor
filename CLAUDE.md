# Bowl Feeder Virtual Sensor - Project Context

## Muc tieu
Luan van thac si: virtual sensor dem + phan loai orientation oc/vit tren
vibratory bowl feeder bang computer vision (YOLO da train san) + air nozzle rejection.

## Kien truc (BAT BUOC)
- 4 layer: infrastructure/ -> core/ -> application/ -> ui/
- Layer tren chi goi xuong layer duoi, KHONG nguoc lai.
- core/ TUYET DOI khong import PySide6 hay ui/ (phai test doc lap).
- Camera/model chi 1 chu so huu: service singleton o application/.
- KHONG hardcode - moi tham so doc tu config/settings.yaml.
- Toa do hinh hoc chuan hoa 0..1, khong pixel tuyet doi.

## Stack
Python + PySide6 (GUI, Windows), Ultralytics YOLO, MindVision (mvsdk),
Kalman filter (tracking), PLC qua Modbus TCP (giai doan sau).

## Thuat toan dem
Zone-based 3 zone + line-crossing. Zone1 detect/classify -> Line1 chot NG/OK
-> Zone2 uoc luong van toc (Kalman) canh timing thoi -> Line2 nozzle
-> Zone3 dem OK part. Chi tiet: docs/algorithm.md.

## Quy uoc
- Type hint cho moi public function. Ten ham/bien tieng Anh.
- Comment "tai sao" bang tieng Viet duoc.

## Trang thai
Dang scaffold skeleton. Tao STUB (docstring + interface + TODO), CHUA implement
logic thuat toan. Uu tien: config_service doc/validate settings.yaml truoc.
