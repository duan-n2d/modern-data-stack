"use strict";
/* Diagram functions. Referenced from content YAML by name (svg: <functionName>). */

function labsSVG(){
  var W = 176, H = 86, Y = 40, step = 206;
  var row = [
    [L('Shop database','Database cửa hàng'), L('change log with|duplicates and deletes','change log có bản trùng|và lệnh xóa'), '#7A869F'],
    [L('1. Apply changes','1. Áp dụng thay đổi'), L('silver equals|the source','silver khớp|với nguồn'), '#0891B2'],
    [L('3. Publish a day','3. Publish một ngày'), L('checked, atomic,|safe to rerun','có kiểm tra, nguyên tử,|chạy lại an toàn'), '#16A34A'],
    [L('Gold revenue','Doanh thu gold'), L('one row per day|and segment','một dòng mỗi ngày|và phân khúc'), '#CA8A04'],
    [L('6. Incident','6. Sự cố'), L('the report is wrong:|find out why','báo cáo sai:|tìm nguyên nhân'), '#DC2626']
  ];
  var s = txt(10, 24, L('Numbers are lab numbers','Số thứ tự là số của lab'), 'lg');
  row.forEach(function(b, i){ s += bx(10 + i * step, Y, W, H, b[0], b[1], b[2]); });
  for(var i = 0; i < 4; i++) s += arrow(10 + i * step + W + 2, Y + H / 2, 10 + (i + 1) * step - 3, Y + H / 2);
  var below = [
    [0, L('2. Late events','2. Sự kiện đến trễ'), L('live totals from|out-of-order events','tổng trực tiếp từ sự kiện|không đúng thứ tự'), '#0E7490'],
    [1, L('4. Iceberg operations','4. Vận hành Iceberg'), L('recover, compact,|expire','khôi phục, gộp file,|expire'), '#7C3AED'],
    [2, L('7. dbt project','7. Dự án dbt'), L('green tests,|wrong revenue','test xanh,|doanh thu sai'), '#EA580C'],
    [3, L('5. Scan cost','5. Chi phí quét'), L('layout that reads|a tenth of the bytes','bố cục chỉ đọc|một phần mười số byte'), '#15803D'],
    [4, L('8. Private data','8. Dữ liệu cá nhân'), L('share the data,|not the people','chia sẻ dữ liệu,|không chia sẻ con người'), '#BE185D']
  ];
  below.forEach(function(b){
    var x = 10 + b[0] * step;
    s += bx(x, 172, W, H, b[1], b[2], b[3]);
    s += b[0] === 4 ? arrow(x - 45, Y + H + 2, x + 25, 169, true) : arrow(x + W / 2, Y + H + 2, x + W / 2, 169, true);  // lab 8 shares the data, not the incident
  });
  return svg(1012, 268, s, L('The labs on one pipeline: a shop database feeds lab 1, which applies changes, and lab 2, which counts late events. Lab 3 publishes gold revenue. Lab 4 maintains the Iceberg table and lab 5 the file layout. Lab 6 is an incident in the revenue report. Lab 7 builds the same revenue with dbt. Lab 8 shares the data with other readers.',
    'Các lab trên một pipeline: database cửa hàng cấp dữ liệu cho lab 1 (áp dụng thay đổi) và lab 2 (đếm sự kiện trễ). Lab 3 publish doanh thu gold. Lab 4 bảo trì bảng Iceberg, lab 5 lo bố cục file. Lab 6 là sự cố trong báo cáo doanh thu. Lab 7 dựng cùng doanh thu đó bằng dbt. Lab 8 chia sẻ dữ liệu cho những người đọc khác.'));
}
