# MATLAB 叠字脚本（备用）

当本机 Python 环境未安装 Pillow 且 MATLAB 可用时，可将下方代码保存为 `overlay_text.m` 后在 MATLAB 中运行。

```matlab
function overlay_text(varargin)
%OVERLAY_TEXT 在底图上叠加精确文字（无字底图 + 字体引擎渲染），导出无水印成品。
%   用法（命名参数）：
%   overlay_text('input','base.png','output','cover.png', ...
%       'lines',{{'第一行',66,[0.1 0.09 0.08]},{'第二行',88,[0.92 0.36 0.08]}}, ...
%       'ratio',[5 2],'height',768,'positions',[48 205; 48 350], ...
%       'extendLeft',true,'cropBottom',124,'fontName','PingFang SC');
%
%   无参数时打印帮助。

if nargin == 0
    help overlay_text;
    return;
end

defaultFont = 'Noto Sans CJK SC';
if ismac
    defaultFont = 'PingFang SC';
elseif ispc
    defaultFont = 'Microsoft YaHei';
end

p = inputParser;
addParameter(p,'input','',@ischar);
addParameter(p,'output','cover.png',@ischar);
addParameter(p,'lines',{},@iscell);
addParameter(p,'ratio',[5 2],@isnumeric);
addParameter(p,'height',768,@isnumeric);
addParameter(p,'positions',[],@isnumeric);
addParameter(p,'extendLeft',false,@islogical);
addParameter(p,'cropTop',0,@isnumeric);
addParameter(p,'cropBottom',0,@isnumeric);
addParameter(p,'shadow',4,@isnumeric);
addParameter(p,'fontName',defaultFont,@ischar);
parse(p,varargin{:});
q = p.Results;

assert(~isempty(q.input),'必须提供 input');
assert(~isempty(q.lines),'必须提供 lines');

H = q.height;
W = round(H * q.ratio(1) / q.ratio(2));

I = imread(q.input);
if q.cropTop > 0 || q.cropBottom > 0
    I = I(1+q.cropTop : end-q.cropBottom, :, :);
end

if q.extendLeft
    % 先按目标高度等比缩放主体，再向左延展或右对齐裁切，防止压扁
    bodyW = max(1, round(size(I,2) * H / size(I,1)));
    I = imresize(I, [H bodyW], 'bicubic');
    if W > bodyW
        edge = I(:, 1:min(80,bodyW), :);
        edge = imresize(edge, [H W-bodyW], 'bicubic');
        I = [edge I];
    elseif W < bodyW
        I = I(:, end-W+1:end, :);
    end
else
    I = imresize(I, [H W], 'bicubic');
end

fig = figure('Color',[1 1 1],'Position',[0 0 W H], ...
    'MenuBar','none','ToolBar','none','Visible','off');
ax = axes('Parent',fig,'Position',[0 0 1 1]);
image(I,'Parent',ax);
axis(ax,'off'); axis(ax,'image'); hold(ax,'on');

n = numel(q.lines);
if isempty(q.positions)
    q.positions = [repmat(60,n,1) (100:130:100+130*(n-1))'];
end

for k = 1:n
    item = q.lines{k};
    txt = item{1};
    fs = item{2};
    col = item{3};
    xy = q.positions(k,:);
    if q.shadow > 0
        text(ax, xy(1)+3, xy(2)+q.shadow, txt, 'FontSize',fs, 'FontName',q.fontName, ...
            'Color',[0 0 0], 'FontWeight','bold','Interpreter','none','VerticalAlignment','top');
    end
    text(ax, xy(1), xy(2), txt, 'FontSize',fs, 'FontName',q.fontName, ...
        'Color',col, 'FontWeight','bold','Interpreter','none','VerticalAlignment','top');
end

tmp = [tempname '.png'];
exportgraphics(fig, tmp, 'Resolution', 100, 'BackgroundColor', 'none');
close(fig);

F = imread(tmp);
out = imresize(F, [H W], 'bicubic');
imwrite(out, q.output);
delete(tmp);

fprintf('OK  %s  %dx%d\n', q.output, size(out,2), size(out,1));
end
```
