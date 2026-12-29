// Raspberry Pi holder that hangs on the side of the trolley.
// It takes the clip of a two-part trolley box (MakerWorld, "RASKOG ... 2.0", liuhaier; not in this repo: its licence
// does not allow sharing). Only the joint is copied, by measuring that box; this plate replaces the box.
// One flat slab, printed face down (the owner's idea): screw recesses and bar point up, only the pocket needs support.
// Drawn as it hangs: x along the rim, centred; y = 0 the top edge, down is negative; z towards the front.
part = "plate";                    // "plate" (turned face down for printing), "check_clip", "check_pi", "view" (these need clip="...stl")
clip = ""; push = 10; lip = 4.95;

// joint, measured on the box
wall_t = 6;           // the clip's arm wraps this much wall, its lip sits right below
// lip and pocket are the same hexagon, point up: the plate hangs on its two slopes and centres itself
win = [[-27.5,-40],[27.5,-40],[27.5,-30],[7.5,-20],[-7.5,-20],[-27.5,-30]];   // the box's pocket (lip 0.1 smaller all round)
win_play = .1; win_d = 5.2;        // box: 0 and 5.0 (lip 4.95); a little extra for the squashed first layer and the support marks
// The bar sits right behind the pocket, as wide as the pocket: it stiffens the thin skin there, sits under the rolled rim, and
// has to be pushed about 1 mm past the clip's long leg, so the clip cannot drop out again. Full from 30 to 35 down, then 45 deg.
bar = 2.5; bar_w = 55; bar_y = [30, 35, 37.5];
// Raspberry Pi in its metal case. The case's own four screws hold it: they come from behind, through this plate, into the
// case. Heads sink in, as on openscad-models/l298n_to_pi_adapter: only 1.5 mm of screw is lost.
pi = [85, 56]; holes = [[3.5,3.5],[3.5,52.5],[61.5,3.5],[61.5,52.5]];
pi_top = 50;                       // the clip's front arm ends 45 below the top edge; the case stands out past the board
screw = 3.4; head_d = 6; floor_h = 1.5;
margin = 2; r = 4; $fn = 48;

w = pi[0] + 2*margin; h = pi_top + pi[1] + margin;
pi0 = [-pi[0]/2, -pi_top - pi[1]];                       // USB-C edge down, USB and network to the right (seen from the front)

module rr(x0, y0, x1, y1, t, r) translate([x0,y0,0]) linear_extrude(t) offset(r) offset(delta=-r) square([x1-x0, y1-y0]);

module plate() {                                         // back at z = 0, front at z = wall_t
  difference() {
    rr(-w/2, -h, w/2, 0, wall_t, r);
    translate([0,0,wall_t-win_d]) linear_extrude(win_d+1) offset(delta=win_play) polygon(win);
    translate([-w/2-1,0,0]) rotate([90,0,90]) linear_extrude(w+2) polygon([[-2.6,wall_t+.01],[.01,wall_t-2.6],[1,wall_t-2.6],[1,wall_t+1],[-2.6,wall_t+1]]);   // room for the clip's inner corner
    for (p = holes) translate([pi0.x+p.x, pi0.y+p.y, 0]) { translate([0,0,-1]) cylinder(d=screw, h=20); translate([0,0,-1]) cylinder(d=head_d, h=wall_t-floor_h+1); }
    for (x = [10, 25.5, 41, 67]) translate([pi0.x+x, pi0.y+10, -1]) rr(0, 0, 11, 36, 20, 3);                // air, and cable ties
  }
  translate([-bar_w/2,0,0]) rotate([90,0,90]) linear_extrude(bar_w) polygon([[-bar_y[0],.01],[-bar_y[0],-bar],[-bar_y[1],-bar],[-bar_y[2],.01]]);
}
module theclip() multmatrix([[-1,0,0,27.4],[0,0,1,-70],[0,1,0,wall_t-17.5],[0,0,0,1]]) scale(.1) import(clip);   // hooked in and seated
module theboard() translate([pi0.x-1.5, pi0.y-1.5, wall_t]) cube([88, 59, 25]);      // the case, size guessed
if (part == "plate") translate([0,0,wall_t]) rotate([0,180,0]) plate();
if (part == "check_clip") intersection() { plate(); theclip(); }
if (part == "check_pi") intersection() { union(){plate(); theclip();} theboard(); }
if (part == "push") intersection() { translate([0,-push,-lip]) plate(); theclip(); }   // on the way in: what has to give
if (part == "view") { color("orange") plate(); color("silver") theclip(); color("green") theboard(); }
